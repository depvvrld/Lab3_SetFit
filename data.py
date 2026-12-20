"""Data preparation and reproducible nested few-shot splits."""
import argparse, csv, hashlib, json, random, re, unicodedata
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

DATASET = "data-silence/rus_news_classifier"
REVISION = "b5a11a2d13b1932ef2a9e9bd09fecb3f4e337f40"
CLASSES = ["climate","conflicts","culture","economy","gloss","health","politics","science","society","sports","travel"]
RU = ["Климат","Конфликты","Культура","Экономика","Светская жизнь","Здоровье","Политика","Наука","Общество","Спорт","Путешествия"]
SHOTS = (8,16,32,64)

def dump(path, obj):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(path)

def canonical(text):
    return " ".join(unicodedata.normalize("NFKC", text).split()).casefold()

def read_raw(local=None):
    if local:
        import pyarrow.parquet as pq
        return {s:pq.read_table(Path(local)/f"{s}.parquet",columns=["news","labels"]).to_pylist() for s in ("train","test")}
    from datasets import load_dataset
    d=load_dataset(DATASET, revision=REVISION)
    return {s:list(d[s]) for s in ("train","test")}

def clean(raw):
    groups=defaultdict(list); bad=Counter(); before={}; lengths={}; chars={}
    for split,rows in raw.items():
        before[split]=Counter(); lengths[split]=[]; chars[split]=[]
        for i,row in enumerate(rows):
            text=row.get("news"); label=row.get("labels")
            if not isinstance(text,str) or not text.strip() or label not in range(len(CLASSES)):
                bad[split]+=1; continue
            text=" ".join(text.split()); label=int(label)
            before[split][label]+=1; lengths[split].append(len(text.split())); chars[split].append(len(text))
            key=hashlib.sha256(canonical(text).encode()).hexdigest()
            groups[key].append({"id":key,"text":text,"label":label,"source_split":split,"index":i})
    clean_rows={"train":[],"test":[]}; duplicates=Counter(); conflicts=0; conflict_rows=0; cross=0
    for g in groups.values():
        if len({r["label"] for r in g})>1:
            conflicts+=1; conflict_rows+=len(g); continue
        if len({r["source_split"] for r in g})>1: cross+=1
        keep=next((r for r in g if r["source_split"]=="test"),g[0])
        clean_rows[keep["source_split"]].append(keep)
        for r in g:
            if r is not keep: duplicates[r["source_split"]]+=1
    def stats(x):
        return dict(zip(["min","median","mean","p95","max"],[float(np.min(x)),float(np.median(x)),float(np.mean(x)),float(np.percentile(x,95)),float(np.max(x))])) if x else {}
    eda={"dataset":DATASET,"revision":REVISION,"raw_count":{s:len(r) for s,r in raw.items()},
         "before":{s:[before[s][i] for i in range(11)] for s in raw},
         "after":{s:[Counter(r["label"] for r in rows)[i] for i in range(11)] for s,rows in clean_rows.items()},
         "invalid":dict(bad),"duplicates_removed":dict(duplicates),"conflict_groups":conflicts,
         "conflict_rows":conflict_rows,"cross_split_groups":cross,
         "words":{s:stats(x) for s,x in lengths.items()},"characters":{s:stats(x) for s,x in chars.items()}}
    for rows in clean_rows.values(): rows.sort(key=lambda r:r["id"])
    return clean_rows,eda,lengths

def splits(rows,seed=42,test_per_class=100):
    rnd=random.Random(seed); out={}; test=[]
    for label in range(11):
        train=[r for r in rows["train"] if r["label"]==label]
        test_group=[r for r in rows["test"] if r["label"]==label]
        rnd.shuffle(train); rnd.shuffle(test_group)
        if len(train)<64 or not test_group: raise ValueError(f"Недостаточно данных класса {CLASSES[label]}")
        if test_per_class and len(test_group)<test_per_class: raise ValueError(f"В test класса {CLASSES[label]} меньше {test_per_class} примеров")
        out[label]=train[:64]
        test.extend(test_group[:test_per_class] if test_per_class else test_group)
    train_sets={n:[r for c in range(11) for r in out[c][:n]] for n in SHOTS}
    rnd.shuffle(test)
    assert not ({r["id"] for r in train_sets[64]} & {r["id"] for r in test})
    return train_sets,test

def save_eda(out,eda,lengths):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    dump(out/"eda.json",eda)
    x=np.arange(11)
    fig,ax=plt.subplots(figsize=(10,5));ax.bar(x-.19,eda["before"]["train"],.38,label="Train (до очистки)")
    ax.bar(x+.19,eda["before"]["test"],.38,label="Test (до очистки)");ax.set_xticks(x,RU,rotation=35,ha="right");ax.set_ylabel("Количество текстов");ax.legend();ax.grid(axis="y",alpha=.2);fig.tight_layout();fig.savefig(out/"eda_classes.png",dpi=150);plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,4.7))
    for s,x in lengths.items():
        p=float(np.percentile(x,99)); ax.hist(np.minimum(x,p),bins=50,alpha=.55,label=s)
    ax.set_xlabel("Слова (значения выше 99-го перцентили ограничены)");ax.set_ylabel("Количество");ax.legend();fig.tight_layout();fig.savefig(out/"eda_length.png",dpi=150);plt.close(fig)

def prepare(out,local,seed,test_per_class):
    rows,eda,lengths=clean(read_raw(local));save_eda(out,eda,lengths)
    train,test=splits(rows,seed,test_per_class)
    manifest={"seed":seed,"test_per_class":test_per_class,"train":{str(k):[r["id"] for r in v] for k,v in train.items()},"test":[r["id"] for r in test]}
    dump(Path(out)/"manifest.json",manifest)
    return train,test,eda

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",default="results/eda");p.add_argument("--local-data");p.add_argument("--seed",type=int,default=42);p.add_argument("--test-per-class",type=int,default=100);a=p.parse_args()
    train,test,eda=prepare(a.out,a.local_data,a.seed,a.test_per_class);print(json.dumps(eda,ensure_ascii=False,indent=2));print("Test:",len(test))
