import argparse,json
from pathlib import Path
import joblib
from data import RU

def predict(run,method,shots,text,device="auto"):
    from sentence_transformers import SentenceTransformer
    import torch
    if not text.strip():raise ValueError("Введите текст новости")
    run=Path(run);folder=run/f"{method}_{shots}"
    model=run/"baseline_encoder" if method=="baseline" else folder/"encoder"
    if device=="auto": device="cuda" if torch.cuda.is_available() else "cpu"
    cfg=json.loads((run/"config.json").read_text(encoding="utf-8"))
    if method=="setfit" and not model.exists() and cfg.get("model_dir"):
        model=Path(__file__).resolve().parent/cfg["model_dir"]/f"setfit_{shots}"
    if not model.exists():
        if method!="baseline":
            raise FileNotFoundError("Веса SetFit не сохранены. Метрики и пример прогноза доступны в results. Для новых прогнозов запустите обучение с опцией сохранения весов.")
        local=cfg.get("model","")
        if local and Path(local).is_dir():
            body=SentenceTransformer(local,device=device)
        else:
            body=SentenceTransformer(cfg["model_id"],device=device,revision=cfg["model_revision"])
    else:body=SentenceTransformer(str(model),device=device)
    body.max_seq_length=cfg["max_length"]
    head=joblib.load(folder/"head.joblib")
    x=body.encode(["query: "+text],normalize_embeddings=True)
    p=head.predict_proba(x)[0]
    return sorted([(RU[int(k)],float(v)) for k,v in zip(head.classes_,p)],key=lambda x:-x[1])

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("run");p.add_argument("method",choices=["baseline","setfit"]);p.add_argument("shots",type=int,choices=[8,16,32,64]);p.add_argument("text");a=p.parse_args()
    print("PREDICTION_JSON:"+json.dumps(predict(a.run,a.method,a.shots,a.text),ensure_ascii=False))
