"""Eight controlled experiments: frozen E5 vs SetFit contrastive tuning."""
import argparse, gc, json, time, random, tempfile, uuid
from pathlib import Path
import numpy as np
from data import CLASSES,RU,SHOTS,prepare,dump

MODEL="intfloat/multilingual-e5-small"
MODEL_REV="614241f622f53c4eeff9890bdc4f31cfecc418b3"

def pref(rows): return ["query: "+r["text"] for r in rows]
def get_labels(rows): return np.array([r["label"] for r in rows],dtype=int)
def metrics(y,p):
    from sklearn.metrics import accuracy_score,precision_recall_fscore_support,confusion_matrix
    pr,rc,f1,_=precision_recall_fscore_support(y,p,labels=list(range(11)),average="macro",zero_division=0)
    return {"accuracy":float(accuracy_score(y,p)),"precision":float(pr),"recall":float(rc),"f1":float(f1),
            "matrix":confusion_matrix(y,p,labels=list(range(11))).tolist()}
def encode(body,rows,batch,device):
    return body.encode(pref(rows),batch_size=batch,device=device,normalize_embeddings=True,show_progress_bar=True,convert_to_numpy=True)
def fit_head(x,y,seed):
    from sklearn.linear_model import LogisticRegression
    return LogisticRegression(C=1.0,solver="lbfgs",max_iter=1000,random_state=seed).fit(x,y)
def evaluate(method,n,head,x,y,test,elapsed,encode_seconds,out):
    import csv
    pred=head.predict(x); prob=head.predict_proba(x); m=metrics(y,pred)
    m.update(method=method,shots=n,train_n=n*11,test_n=len(y),train_seconds=elapsed,test_encode_seconds=encode_seconds)
    run=Path(out)/f"{method}_{n}";run.mkdir(exist_ok=True,parents=True)
    dump(run/"metrics.json",m)
    with (run/"predictions.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(["id","true","pred","confidence","text_excerpt"])
        for r,a,b,c in zip(test,y,pred,prob.max(axis=1)):w.writerow([r["id"],CLASSES[a],CLASSES[b],float(c),r["text"][:140]])
    print(f"{method} {n}: Accuracy={m['accuracy']:.4f}, F1={m['f1']:.4f}",flush=True)
    return m

def predict_in_memory(body,head,text,device):
    x=body.encode(["query: "+text],normalize_embeddings=True,device=device,convert_to_numpy=True)
    p=head.predict_proba(x)[0]
    return sorted([(RU[int(k)],float(v)) for k,v in zip(head.classes_,p)],key=lambda x:-x[1])

def main(args):
    import torch, joblib
    from datasets import Dataset
    from setfit import SetFitModel,Trainer,TrainingArguments
    from transformers import set_seed
    from reports import export
    out=Path(args.out).resolve();out.mkdir(parents=True,exist_ok=True)
    if (out/"summary.json").exists():raise ValueError("Для нового эксперимента выберите пустой каталог")
    if args.device=="auto": device="cuda" if torch.cuda.is_available() else "cpu"
    else: device=args.device
    if device=="cuda" and not torch.cuda.is_available():raise RuntimeError("CUDA недоступна. Проверьте установку CUDA-версии PyTorch.")
    if not 16<=args.max_length<=512 or min(args.batch,args.epochs,args.iterations)<1 or args.test_per_class<0:
        raise ValueError("Некорректные параметры")
    torch.set_num_threads(args.threads)
    set_seed(args.seed)
    cfg=vars(args).copy();cfg.update(device=device,model_revision=MODEL_REV,model_id=MODEL,dataset_id="data-silence/rus_news_classifier",torch=torch.__version__,hardware=torch.cuda.get_device_name(0) if device=="cuda" else "CPU")
    # By default no large models are stored, neither in results nor elsewhere.
    # An opt-in local cache allows later arbitrary SetFit inference.
    model_dir=None
    if args.save_models:
        relative=Path(".model_cache")/(out.name+"_"+uuid.uuid4().hex[:8])
        model_dir=Path(__file__).resolve().parent/relative
        model_dir.mkdir(parents=True,exist_ok=False)
        cfg["model_dir"]=relative.as_posix()
    dump(out/"config.json",cfg)
    print("Подготовка датасета…",flush=True)
    train,test,_=prepare(out,args.local_data,args.seed,args.test_per_class)
    yt=get_labels(test)
    # SetFit 1.1.3 does not forward the revision to its SentenceTransformer body.
    # Resolve the pinned snapshot explicitly before each fresh initialization.
    if Path(args.model).exists():
        model_path=str(Path(args.model).resolve())
    else:
        from huggingface_hub import snapshot_download
        model_path=snapshot_download(args.model,revision=MODEL_REV,allow_patterns=["config.json","model.safetensors","modules.json","1_Pooling/config.json","sentence_bert_config.json","tokenizer.json","tokenizer_config.json","special_tokens_map.json","sentencepiece.bpe.model"])
    def fresh():
        set_seed(args.seed)
        model=SetFitModel.from_pretrained(model_path,device=device)
        model.model_body.max_seq_length=args.max_length
        return model
    results=[]
    example_text="Сборная России одержала победу в товарищеском футбольном матче. Тренер команды отметил хорошую игру нападающих во втором тайме."
    example={"text":example_text,"expected":"Спорт","predictions":{}}
    def record(m):
        results.append(m);dump(out/"summary.json",results);export(out)
    # The full set of frozen embeddings is cached once. Smaller training sets are subsets.
    frozen=fresh()
    t=time.perf_counter();xall=encode(frozen.model_body,train[64],args.batch,device);train_enc=time.perf_counter()-t
    t=time.perf_counter();xt=encode(frozen.model_body,test,args.batch,device);test_enc=time.perf_counter()-t
    idmap={r["id"]:i for i,r in enumerate(train[64])}
    dump(out/"baseline_encoding.json",{"train_704_seconds":train_enc,"test_seconds":test_enc})
    for n in SHOTS:
        rows=train[n]; x=xall[[idmap[r["id"]] for r in rows]]
        t=time.perf_counter();head=fit_head(x,get_labels(rows),args.seed);elapsed=time.perf_counter()-t
        m=evaluate("baseline",n,head,xt,yt,test,elapsed,test_enc,out);joblib.dump(head,out/f"baseline_{n}"/"head.joblib");record(m)
    example["predictions"]["baseline"]=predict_in_memory(frozen.model_body,head,example_text,device)[:3]
    # Frozen E5 already exists in the Hugging Face cache; no duplicate weights.
    del frozen;gc.collect()
    if device=="cuda":torch.cuda.empty_cache()
    for n in SHOTS:
        print(f"SetFit: {n} примеров на класс",flush=True)
        model=fresh();rows=train[n];y=get_labels(rows)
        ds=Dataset.from_dict({"text":pref(rows),"label":y.tolist()})
        run=out/f"setfit_{n}";run.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="lab3_setfit_") as tmp:
            opts=TrainingArguments(output_dir=tmp,batch_size=args.batch,num_epochs=args.epochs,
                num_iterations=args.iterations,body_learning_rate=args.lr,max_length=args.max_length,
                seed=args.seed,report_to="none",save_strategy="no",logging_steps=10,
                max_steps=args.max_steps,show_progress_bar=True)
            trainer=Trainer(model=model,args=opts,train_dataset=ds)
            t=time.perf_counter()
            trainer.train_embeddings(ds["text"],ds["label"],args=opts)
        x=encode(model.model_body,rows,args.batch,device);head=fit_head(x,y,args.seed);elapsed=time.perf_counter()-t
        t=time.perf_counter();xt=encode(model.model_body,test,args.batch,device);enc=time.perf_counter()-t
        m=evaluate("setfit",n,head,xt,yt,test,elapsed,enc,out)
        if model_dir is not None:model.model_body.save(str(model_dir/f"setfit_{n}"))
        joblib.dump(head,run/"head.joblib");record(m)
        if n==64:example["predictions"]["setfit"]=predict_in_memory(model.model_body,head,example_text,device)[:3]
        del trainer,model;gc.collect()
        if device=="cuda":torch.cuda.empty_cache()
    dump(out/"example.json",example)
    from compact_results import summarize
    summarize(out)
    from report_docx import build
    build(out,out/"Отчет_ЛР3_результаты.docx")
    print("Готово: "+str(out),flush=True)

def parser():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",default="results/run");p.add_argument("--local-data");p.add_argument("--model",default=MODEL)
    p.add_argument("--device",choices=["auto","cpu","cuda"],default="auto");p.add_argument("--seed",type=int,default=42);p.add_argument("--test-per-class",type=int,default=100)
    p.add_argument("--batch",type=int,default=16);p.add_argument("--max-length",type=int,default=256);p.add_argument("--epochs",type=int,default=1);p.add_argument("--iterations",type=int,default=4);p.add_argument("--lr",type=float,default=2e-5);p.add_argument("--max-steps",type=int,default=-1);p.add_argument("--threads",type=int,default=6)
    p.add_argument("--save-models",action="store_true",help="Сохранить веса SetFit отдельно в .model_cache для последующей классификации")
    return p
if __name__=="__main__":main(parser().parse_args())
