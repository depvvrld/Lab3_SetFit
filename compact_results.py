"""Small, self-contained result packages for the eight Lab 3 experiments."""
import argparse
import csv
import json
import shutil
import tempfile
from pathlib import Path

SHOTS = (8, 16, 32, 64)
METHODS = ("baseline", "setfit")
EXPECTED = {(m, n) for m in METHODS for n in SHOTS}
CLASSES = ("climate","conflicts","culture","economy","gloss","health","politics","science","society","sports","travel")
NAMES = ("Климат","Конфликты","Культура","Экономика","Светская жизнь","Здоровье","Политика","Наука","Общество","Спорт","Путешествия")
METRICS = ("accuracy","precision","recall","f1")
TOP_FILES = ("config.json","manifest.json","eda.json","eda_classes.png","eda_length.png",
             "baseline_encoding.json","summary.json","comparison.csv","comparison.png",
             "example.json","verification.txt","Отчет_ЛР3_результаты.docx")
RUN_FILES = ("metrics.json","predictions.csv","confusion.png","head.joblib")

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def write_csv(path, fields, rows):
    with path.open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)

def summarize(out):
    """Produce reviewer-friendly files from measured results, not estimates."""
    out=Path(out)
    rows=read(out/"summary.json")
    by={(r["method"],int(r["shots"])):r for r in rows}
    if set(by)!=EXPECTED or len(rows)!=len(EXPECTED):
        raise ValueError("Для полного экспорта нужны все восемь опытов")
    class_rows=[]
    test_ids=None
    for (method,n),r in sorted(by.items(),key=lambda item:(item[0][1],item[0][0])):
        run=out/f"{method}_{n}"
        if not (run/"metrics.json").is_file() or not (run/"predictions.csv").is_file():
            raise ValueError(f"Отсутствуют исходные результаты {run.name}")
        if read(run/"metrics.json")!=r:
            raise ValueError(f"Метрики в summary.json и {run.name}/metrics.json различаются")
        matrix=[[0]*len(CLASSES) for _ in CLASSES]
        lookup={name:i for i,name in enumerate(CLASSES)}
        ids=[]
        with (run/"predictions.csv").open(encoding="utf-8-sig",newline="") as f:
            for p in csv.DictReader(f):
                ids.append(p["id"])
                matrix[lookup[p["true"]]][lookup[p["pred"]]]+=1
        if not ids or len(ids)!=r["test_n"] or len(ids)!=len(set(ids)) or matrix!=r["matrix"]:
            raise ValueError(f"Матричные данные {run.name} не согласуются с прогнозами")
        if test_ids is None:test_ids=set(ids)
        if set(ids)!=test_ids:raise ValueError("Тестовые выборки отличаются")
        scores=[]
        for i,name in enumerate(NAMES):
            tp=matrix[i][i]; support=sum(matrix[i]); predicted=sum(row[i] for row in matrix)
            precision=tp/predicted if predicted else 0
            recall=tp/support if support else 0
            f1=2*precision*recall/(precision+recall) if precision+recall else 0
            scores.append((precision,recall,f1))
            class_rows.append([method,n,CLASSES[i],name,support,predicted,tp,precision,recall,f1])
        values=[sum(matrix[i][i] for i in range(len(CLASSES)))/len(ids)]+[sum(x[j] for x in scores)/len(CLASSES) for j in range(3)]
        if any(abs(values[j]-float(r[k]))>1e-8 for j,k in enumerate(METRICS)):
            raise ValueError(f"Не совпадают пересчитанные метрики: {run.name}")
    write_csv(out/"class_metrics.csv",["method","shots","class","class_ru","support","predicted","correct","precision","recall","f1"],class_rows)
    delta=[]
    for n in SHOTS:
        a,b=by["baseline",n],by["setfit",n]
        delta.append([n,a["train_n"],a["test_n"],*[value for key in METRICS for value in (a[key],b[key],100*(b[key]-a[key]))]])
    write_csv(out/"comparison_by_shots.csv",["shots","train_n","test_n"]+[col for key in METRICS for col in (f"{key}_e5",f"{key}_setfit",f"{key}_delta_pp")],delta)
    cfg=read(out/"config.json")
    e=read(out/"eda.json")
    lines=["# ЛР №3. Вариант 3 — результаты экспериментов","",
           "Датасет: Rus News Classifier, 11 классов. Сравнение исходного multilingual E5-small с контрастивно дообученным SetFit. Одинаковая тестовая выборка и вложенные обучающие подвыборки.","",
           f"- Устройство: {cfg.get('hardware',cfg.get('device','не указано'))}; seed: {cfg.get('seed','не указан')}.",
           f"- Максимум токенов: {cfg.get('max_length','—')}; batch: {cfg.get('batch','—')}; эпохи SetFit: {cfg.get('epochs','—')}; пар каждого типа: {cfg.get('iterations','—')}.",
           f"- Лимит шагов обучения: {cfg.get('max_steps','—')} (-1 = без ограничения); всего объектов Test: {len(test_ids)}.",
           f"- Исходные данные: Train {e['raw_count']['train']}; Test {e['raw_count']['test']}.",
           "- Метрики пересчитаны по фактическим CSV-предсказаниям; проверено совпадение восьми тестовых выборок.","",
           "## Итоговые метрики (%, macro для Precision, Recall и F1)","",
           "| Примеров/класс | Метод | Accuracy | Precision | Recall | F1 |","|---:|---|---:|---:|---:|---:|"]
    for n in SHOTS:
        for method in METHODS:
            r=by[method,n]
            lines.append(f"| {n} | {'E5' if method=='baseline' else 'SetFit'} | "+" | ".join(f"{100*r[k]:.2f}" for k in METRICS)+" |")
    lines+=["","## Разница SetFit − E5 (п.п. Macro F1)",""]+[f"- {n} примеров на класс: {100*(by['setfit',n]['f1']-by['baseline',n]['f1']):+.2f}" for n in SHOTS]
    lines+=["","## Что открыть проверяющему","",
            "- comparison.png — графики сравнения четырёх метрик.",
            "- comparison.csv и comparison_by_shots.csv — общие метрики и разница методов; базовые значения в долях, разница в процентных пунктах.",
            "- eda.json, eda_classes.png, eda_length.png — статистика датасета и графики EDA.",
            "- class_metrics.csv — показатели по каждому из 11 классов в каждом опыте.",
            "- baseline_8 … baseline_64 и setfit_8 … setfit_64 — фактические предсказания Test, матрицы ошибок, метрики отдельного опыта и маленькие головы логистической регрессии.",
            "- config.json, manifest.json — параметры и идентификаторы фиксированных выборок.",
            "- baseline_encoding.json — время получения исходных эмбеддингов.",
            "- example.json — пример классификации, если он сохранён.",
            "- Отчет_ЛР3_результаты.docx — отчёт, если он был сформирован.",
            "", "Полные веса нейросетей, датасет и checkpoints в пакет не входят: они не нужны для проверки уже полученных метрик. Для новых предсказаний SetFit нужны сохранённые отдельно веса или повторное обучение."]
    (out/"README.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    (out/"verification.txt").write_text("PASS: 8 опытов, одинаковые ID Test, матрицы ошибок и четыре метрики совпадают с пересчётом по predictions.csv.\n",encoding="utf-8")

def compact(source, destination=None):
    """Make a new verified copy; no originals or weights are modified."""
    source=Path(source).resolve()
    if not (source/"summary.json").is_file():raise ValueError("Укажите папку завершённого запуска с summary.json")
    destination=Path(destination).resolve() if destination else source.with_name(source.name+"_compact")
    if destination.exists():raise FileExistsError(f"Каталог уже существует: {destination}. Выберите новый.")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".compact_",dir=destination.parent) as temp:
        target=Path(temp)/"bundle";target.mkdir()
        for name in TOP_FILES:
            f=source/name
            if f.is_file():shutil.copy2(f,target/name)
        for method,n in sorted(EXPECTED):
            src=source/f"{method}_{n}";dst=target/src.name;dst.mkdir()
            for name in RUN_FILES:
                if (src/name).is_file():shutil.copy2(src/name,dst/name)
        summarize(target)
        # Rebuild missing plots and CSV from verified metrics, if needed.
        if not (target/"comparison.png").is_file() or not (target/"comparison.csv").is_file() or any(not (target/f"{m}_{n}"/"confusion.png").is_file() for m,n in EXPECTED):
            from reports import export
            export(target)
        if not (target/"Отчет_ЛР3_результаты.docx").is_file():
            try:
                from report_docx import build
                build(target,target/"Отчет_ЛР3_результаты.docx")
            except Exception as exc:
                print(f"Предупреждение: отчёт Word не создан ({exc}). Метрики и графики сохранены.")
        target.rename(destination)
    return destination

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Скопировать только проверяемые результаты, без весов.")
    p.add_argument("source",help="Папка старого запуска");p.add_argument("--out",help="Новая папка")
    args=p.parse_args()
    path=compact(args.source,args.out)
    size=sum(f.stat().st_size for f in path.rglob("*") if f.is_file())/1024**2
    print(f"Готово: {path} ({size:.2f} МБ). Исходная папка не изменена.")
