"""Build comparison plots, confusion matrices and CSV from actual predictions."""
from pathlib import Path
import csv,json
import numpy as np
from data import RU,SHOTS

def export(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out=Path(out); rows=json.loads((out/"summary.json").read_text(encoding="utf-8"))
    fields=["method","shots","train_n","test_n","accuracy","precision","recall","f1","train_seconds","test_encode_seconds"]
    with (out/"comparison.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)
    fig,axs=plt.subplots(2,2,figsize=(10,7),sharex=True)
    for ax,metric in zip(axs.ravel(),["accuracy","precision","recall","f1"]):
        for method,label,color in [("baseline","Исходные E5","#3264a8"),("setfit","SetFit","#db7934")]:
            vals=sorted([r for r in rows if r["method"]==method],key=lambda r:r["shots"])
            if vals:ax.plot([r["shots"] for r in vals],[100*r[metric] for r in vals],"o-",label=label,color=color)
        ax.set_title(metric+" (%)");ax.set_xticks(SHOTS);ax.set_ylim(0,100);ax.grid(alpha=.25);ax.legend(fontsize=9)
    fig.supxlabel("Обучающих примеров на класс");fig.tight_layout();fig.savefig(out/"comparison.png",dpi=150);plt.close(fig)
    for r in rows:
        path=out/f"{r['method']}_{r['shots']}"; matrix=np.array(r["matrix"])
        fig,ax=plt.subplots(figsize=(9,8));im=ax.imshow(matrix,cmap="Blues")
        ax.set_xticks(range(11),RU,rotation=50,ha="right");ax.set_yticks(range(11),RU);ax.set_xlabel("Предсказанный класс");ax.set_ylabel("Истинный класс")
        for i in range(11):
            for j in range(11):ax.text(j,i,str(matrix[i,j]),ha="center",va="center",fontsize=8,color="white" if matrix[i,j]>matrix.max()/2 else "#222")
        fig.colorbar(im,ax=ax,shrink=.75);fig.tight_layout();fig.savefig(path/"confusion.png",dpi=150);plt.close(fig)

if __name__=="__main__":
    import sys
    export(sys.argv[1])
