"""Generate a Word report from the actual run directory (no invented metrics)."""
import csv,json,sys
from pathlib import Path
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.shared import Cm,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from data import CLASSES,RU,SHOTS

def build(source,target):
    source=Path(source);target=Path(target);target.parent.mkdir(parents=True,exist_ok=True)
    def read(name,default):
        path=source/name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    e=read("eda.json",{});cfg=read("config.json",{}); rows=read("summary.json",[]);m={(r["method"],r["shots"]):r for r in rows}
    d=Document();s=d.sections[0];s.page_width=Cm(21);s.page_height=Cm(29.7);s.left_margin=Cm(3);s.right_margin=Cm(1.5);s.top_margin=Cm(2);s.bottom_margin=Cm(2)
    s.different_first_page_header_footer=True
    for name in ["Normal","Heading 1","Heading 2","Heading 3","Caption"]:
        st=d.styles[name];st.font.name="Times New Roman";st.font.size=Pt(14);st.font.color.rgb=RGBColor(0,0,0)
        rf=st.element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("asciiTheme","hAnsiTheme","eastAsiaTheme","cstheme","csTheme"):
            rf.attrib.pop(qn("w:"+attr),None)
        for attr in ("ascii","hAnsi","eastAsia","cs"):rf.set(qn("w:"+attr),"Times New Roman")
        st.paragraph_format.space_after=Pt(0);st.paragraph_format.space_before=Pt(0);st.paragraph_format.line_spacing=1.5
        if name.startswith("Heading"):st.font.bold=True;st.paragraph_format.keep_with_next=True
    n=d.styles["Normal"];n.paragraph_format.first_line_indent=Cm(1.25);n.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    footer=s.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER;footer.paragraph_format.first_line_indent=0
    fld=OxmlElement("w:fldSimple");fld.set(qn("w:instr"),"PAGE");footer._p.append(fld)
    def p(text="",align=None,size=14,bold=False,indent=True,after=0):
        x=d.add_paragraph();x.paragraph_format.space_after=Pt(after)
        if not indent:x.paragraph_format.first_line_indent=Cm(0)
        if align is not None:x.alignment=align
        r=x.add_run(text);r.font.name="Times New Roman";r.font.size=Pt(size);r.bold=bold;return x
    def h(text,level=1):
        x=d.add_paragraph(text,style=f"Heading {level}");x.paragraph_format.first_line_indent=0;x.paragraph_format.space_before=Pt(10);x.paragraph_format.space_after=Pt(4);return x
    def table(headers,rows,widths=None,fontsize=12,style="Table Grid"):
        t=d.add_table(rows=1,cols=len(headers));t.style=style;t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
        if widths:
            for c,w in zip(t.columns,widths):c.width=Cm(w)
        for k,r in enumerate([headers,*rows]):
            cells=t.rows[0].cells if k==0 else t.add_row().cells
            for j,(cell,val) in enumerate(zip(cells,r)):
                if widths:cell.width=Cm(widths[j])
                cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                par=cell.paragraphs[0];par.paragraph_format.first_line_indent=0;par.paragraph_format.line_spacing=1.05;par.paragraph_format.space_after=Pt(1.5);par.paragraph_format.space_before=Pt(1.5)
                par.alignment=WD_ALIGN_PARAGRAPH.LEFT if j==0 else WD_ALIGN_PARAGRAPH.CENTER
                run=par.add_run(str(val));run.font.name="Times New Roman";run.font.size=Pt(fontsize);run.bold=k==0
            trPr=t.rows[k]._tr.get_or_add_trPr();trPr.append(OxmlElement("w:cantSplit"))
            if k==0:trPr.append(OxmlElement("w:tblHeader"))
        return t
    def caption(text):
        x=p(text,WD_ALIGN_PARAGRAPH.LEFT,13,indent=False);x.paragraph_format.keep_with_next=True
    def pic(name,caption_text,width=15):
        f=source/name
        if not f.exists():return
        x=d.add_paragraph();x.alignment=WD_ALIGN_PARAGRAPH.CENTER;x.paragraph_format.first_line_indent=0;x.paragraph_format.line_spacing=1;x.paragraph_format.keep_with_next=True;x.add_run().add_picture(str(f),width=Cm(width))
        p(caption_text,WD_ALIGN_PARAGRAPH.CENTER,13,indent=False)
    def br():d.add_page_break()
    def pct(v):return f"{100*v:.2f}".replace(".",",")
    def fl(v):return f"{v:.2f}".replace(".",",")
    def c(v):return f"{v:,}".replace(","," ")
    # Cover follows the supplied report's institutional layout.
    p("МИНОБРНАУКИ РОССИИ",WD_ALIGN_PARAGRAPH.CENTER,12,indent=False)
    p("федеральное государственное бюджетное образовательное учреждение\nвысшего образования\n«Санкт-Петербургский государственный технологический институт\n(технический университет)»\nСПбГТИ(ТУ)",WD_ALIGN_PARAGRAPH.CENTER,12,indent=False,after=15)
    cover=[("УГНС","09.00.00","Информатика и вычислительная техника"),("Направление подготовки","09.03.01","Информатика и вычислительная техника"),("Направленность (профиль)","","Системы автоматизированного проектирования"),("Факультет","","Информационных технологий и управления"),("Кафедра","","Систем автоматизированного проектирования и управления"),("Учебная дисциплина","","Искусственный интеллект в автоматизированных системах"),("Курс 4","","Группа 433")]
    t=d.add_table(rows=0,cols=3);t.autofit=False
    for col,w in zip(t.columns,[5,2.2,9.3]):col.width=Cm(w)
    for row in cover:
        cells=t.add_row().cells
        for cell,txt,w in zip(cells,row,[5,2.2,9.3]):
            cell.width=Cm(w);x=cell.paragraphs[0];x.paragraph_format.first_line_indent=0;x.alignment=WD_ALIGN_PARAGRAPH.LEFT;x.paragraph_format.line_spacing=1.05;x.paragraph_format.space_after=Pt(5);r=x.add_run(txt);r.font.size=Pt(12)
    p("",indent=False,after=22)
    p("Отчет по лабораторной работе №3",WD_ALIGN_PARAGRAPH.CENTER,14,True,False)
    p("Исследование контрастивного дообучения текстовых эмбеддингов с использованием SetFit",WD_ALIGN_PARAGRAPH.CENTER,14,True,False)
    p("Вариант 3",WD_ALIGN_PARAGRAPH.CENTER,14,True,False,after=35)
    p("Студенты                 _________________                А. А. Шаханов",size=12,indent=False)
    p("                                  _________________                В. П. Агеева",size=12,indent=False)
    p("                                  _________________                Анистенок",size=12,indent=False,after=16)
    p("Преподаватели       _________________                М. А. Тетерин",size=12,indent=False)
    p("                                  _________________                Б. С. Клюев",size=12,indent=False,after=35)
    p("Санкт-Петербург\n2026",WD_ALIGN_PARAGRAPH.CENTER,12,indent=False)
    br()
    h("1 Постановка задачи и цель работы")
    p("Цель работы – изучить методы обработки текстов с использованием предобученных языковых моделей, исследовать контрастивное дообучение текстовых эмбеддингов в условиях малого количества размеченных данных.")
    p("По варианту 3 требуется решить задачу тематической классификации новостей набора Rus News Classifier (11 классов) с помощью модели Multilingual E5-small. Для 8, 16, 32 и 64 обучающих текстов на класс необходимо сравнить качество классификации на исходных эмбеддингах и эмбеддингах после контрастивного дообучения SetFit. Обе схемы используют логистическую регрессию. Сравнение проводится на одной независимой тестовой выборке.")
    h("1.1 Подготовка данных",2)
    p("Использован открытый набор data-silence/rus_news_classifier [1]. Исходные поля news и labels содержат русскоязычный текст новости и числовой код класса. Программа сохраняет исходное разделение Train/Test, проверяет непустые тексты и метки, нормализует Unicode и пробельные символы для поиска дубликатов, вычисляет SHA-256 по нормализованному тексту. Группы с конфликтующими метками удаляются. Если одинаковый текст встречается в Train и Test, сохраняется запись Test; остальные удаляются.")
    if e:
        caption("Таблица 1 – Распределение новостей до и после очистки")
        table(["Класс","Train до","Test до","Train после","Test после"],[[RU[i],c(e["before"]["train"][i]),c(e["before"]["test"][i]),c(e["after"]["train"][i]),c(e["after"]["test"][i])] for i in range(11)]+[["Всего",c(e["raw_count"]["train"]),c(e["raw_count"]["test"]),c(sum(e["after"]["train"])),c(sum(e["after"]["test"]))]],[5.3,2.8,2.8,2.8,2.8],11)
        p(f'Исходный набор содержит {c(sum(e["raw_count"].values()))} новостей. Удалено {sum(e["duplicates_removed"].values())} повторных записей, {e["conflict_rows"]} записей из {e["conflict_groups"]} групп с конфликтными метками. Выявлено {e["cross_split_groups"]} групп одинаковых текстов в обеих выборках. Некорректных записей: {sum(e["invalid"].values())}. Поиск не выявляет смысловые дубликаты с отличающейся формулировкой.')
        h("1.2 Разведочный анализ данных",2);pic("eda_classes.png","Рисунок 1 – Распределение классов в исходном наборе",15.5)
        p("Распределение не является строго равномерным: наиболее представленный класс в исходной обучающей выборке – "+RU[max(range(11),key=lambda i:e["before"]["train"][i])].lower()+", наименее представленный – "+RU[min(range(11),key=lambda i:e["before"]["train"][i])].lower()+". Для исключения влияния дисбаланса на выбор few-shot примеров используется одинаковое число новостей каждого класса.")
        caption("Таблица 2 – Длина текстов до очистки (число слов)")
        table(["Выборка","Минимум","Медиана","Среднее","P95","Максимум"],[[s]+[fl(e["words"][s][k]) if k=="mean" else str(round(e["words"][s][k])) for k in ("min","median","mean","p95","max")] for s in ("train","test")],[3.3,2.6,2.6,2.6,2.5,2.9],11)
        pic("eda_length.png","Рисунок 2 – Гистограммы длины новостей",15.5)
        p("Тексты представляют собой новости с различными тематическими словами, именами собственными, названиями организаций и числовыми данными. Большинство документов существенно длиннее одного предложения; длина в словах не совпадает с длиной в токенах. Усечение ограничивает вычислительные затраты, но может удалять сведения, необходимые для классификации.")
    h("2 Теоретическая база")
    h("2.1 Multilingual E5-small",2)
    p("Multilingual E5-small – предобученная многоязычная модель текстовых эмбеддингов [2]. Она основана на энкодере трансформера с 12 слоями и формирует 384-мерные векторы. Токенизатор разбивает текст на токены, добавляет специальные токены и маску внимания. Контекстные векторы токенов получаются при помощи многоголового механизма self-attention. Затем применяется mean pooling с учетом маски; вектор нормализуется по L2-норме.")
    p("Вход в обеих схемах приводится к виду «query: текст новости». Этот префикс предусмотрен рекомендациями E5 для задач классификации. Контекст модели ограничен 512 токенами; фактическое значение задается в параметрах эксперимента.")
    p("e = (Σᵢ mᵢhᵢ) / (Σᵢ mᵢ);     z = e / ‖e‖₂",WD_ALIGN_PARAGRAPH.CENTER,indent=False)
    p("Здесь hᵢ – выходной вектор i-го токена, mᵢ – маска внимания (1 для действительного токена, 0 для дополнения), z – нормализованный эмбеддинг новости.")
    h("2.2 Контрастивное дообучение SetFit",2)
    p("SetFit (Sentence Transformer Fine-tuning) предназначен для классификации при ограниченном количестве размеченных текстов [3, 4]. На первом этапе из обучающих новостей формируются пары: положительная пара имеет одинаковые тематические метки (целевое сходство 1), отрицательная – разные метки (целевое сходство 0). Для двух нормализованных векторов рассчитывается косинусное сходство:")
    p("cos(z₁, z₂) = (z₁ · z₂) / (‖z₁‖₂ ‖z₂‖₂)",WD_ALIGN_PARAGRAPH.CENTER,indent=False)
    p("L = (cos(z₁, z₂) − y)²,     y ∈ {0, 1}",WD_ALIGN_PARAGRAPH.CENTER,indent=False)
    p("CosineSimilarityLoss минимизирует средний квадрат отклонения сходства от целевой метки. При обратном распространении ошибки обновляются параметры энкодера; представления новостей одного класса сближаются, а сходство разных классов уменьшается. После контрастивного этапа энкодер замораживается, а на новых эмбеддингах обучается классификатор. Для каждого значения k загружается одна и та же исходная модель, поэтому опыт с 64 примерами не является продолжением опыта с 32 примерами.")
    h("2.3 Логистическая регрессия",2)
    p("Многоклассовая логистическая регрессия преобразует вектор z в 11 линейных оценок. Softmax нормализует их в распределение вероятностей. При обучении минимизируется отрицательное логарифмическое правдоподобие истинной метки с L2-регуляризацией. В обеих схемах используются одинаковые параметры C = 1 и solver = lbfgs. Различие сравниваемых подходов заключается только в адаптации энкодера.")
    p("p(y = k | z) = exp(wₖᵀz + bₖ) / Σⱼ exp(wⱼᵀz + bⱼ)",WD_ALIGN_PARAGRAPH.CENTER,indent=False)
    h("3 Описание разработанной системы")
    p("Разработано настольное приложение на Python с графическим интерфейсом Tkinter. Модель и обучение реализованы с использованием PyTorch, Sentence Transformers и SetFit. Scikit-learn формирует классификационную голову и вычисляет метрики; Matplotlib строит графики и матрицы ошибок.")
    caption("Таблица 3 – Назначение модулей")
    table(["Модуль","Назначение"],[["app.py","Интерфейс, управление запуском, просмотр результатов и классификация"],["data.py","Загрузка, очистка, EDA, вложенные стратифицированные подвыборки"],["engine.py","Обучение E5/SetFit, сравнение моделей, сохранение весов и метрик"],["reports.py","Графики сравнения, матрицы ошибок, CSV"],["predict.py","Классификация отдельной новости"],["report_docx.py","Формирование Word-отчета на основе фактических результатов"],["test_data.py","Автоматические тесты очистки, разбиения и метрик"]],[4.4,12.1],12)
    h("3.1 Алгоритм исследования",2)
    for step in ["1. Загрузить датасет, очистить тексты и сохранить EDA.","2. Для каждого класса перемешать Train с seed и выбрать первые 64 записи. Вложенные выборки 8, 16, 32 и 64 формируются из общего порядка; сохранить идентификаторы в manifest.json.","3. На исходной E5 один раз вычислить эмбеддинги 704 обучающих и всех выбранных тестовых текстов. Для каждого k обучить отдельную логистическую регрессию на соответствующих эмбеддингах.","4. Для каждого k загрузить исходный энкодер, сформировать пары SetFit только из k текстов каждого класса, дообучить энкодер и получить новые эмбеддинги. Обучить такую же логистическую регрессию.","5. Для каждой из восьми конфигураций получить предсказания на неизменной тестовой выборке. Сохранить метрики, матрицы ошибок, предсказания, энкодеры и головы."]:p(step)
    h("3.2 Графический интерфейс",2)
    p("Вкладка «Эксперименты» позволяет выбрать каталог, устройство CPU/CUDA, размер пакета, длину контекста, число эпох и пар, seed и размер тестовой выборки. «Результаты и EDA» содержит таблицу метрик, графики и формирование отчета. Вкладка «Классификация» позволяет выбрать метод и k, ввести произвольный текст и получить вероятности 11 классов после загрузки сохраненной модели. Журнал отображает сообщения процесса обучения. Длительные вычисления выполняются отдельным процессом и не блокируют основной интерфейс.")
    h("4 Результаты работы и тестирования")
    h("4.1 Параметры эксперимента",2)
    if cfg:
        config_rows=[("Модель","intfloat/multilingual-e5-small"),("Размеры Train", "88, 176, 352, 704 (11 классов)"),("Test",f'{cfg["test_per_class"]} на класс' if cfg["test_per_class"] else "Весь очищенный Test"),("Устройство",cfg.get("hardware",cfg.get("device"))),("Seed",cfg["seed"]),("Максимум токенов",cfg["max_length"]),("Batch size",cfg["batch"]),("Эпохи SetFit",cfg["epochs"]),("Пар каждого типа на пример",cfg["iterations"]),("Лимит шагов SetFit",cfg["max_steps"] if cfg["max_steps"]>0 else "Нет"),("Learning rate",cfg["lr"]),("Токенизация","query: + текст; усечение; mean pooling"),("Классификатор","LogisticRegression, C = 1, lbfgs")]
        caption("Таблица 4 – Фактические настройки серии")
        table(["Параметр","Значение"],config_rows,[7.1,9.4],12)
        if cfg.get("max_steps",-1)>0: p("Серия выполнена в сокращенном вычислительном режиме: ограничено число шагов контрастивного обучения, длина входа и объем тестирования. Результаты являются фактическими для указанной конфигурации, но не характеризуют максимальное качество модели. Для более надежного сравнения следует повторить запуск без ограничения шагов, с большим контекстом и несколькими seed.")
    h("4.2 Метрики классификации",2)
    p("Accuracy – доля правильных предсказаний; Precision и Recall вычисляются для каждого класса как TP/(TP+FP) и TP/(TP+FN); F1 = 2·Precision·Recall/(Precision+Recall). Macro-метрики усредняются по всем 11 классам без весов. При нулевом знаменателе используется значение 0. При одинаковом количестве тестовых примеров каждого класса Accuracy и Macro Recall совпадают.")
    if rows:
        caption("Таблица 5 – Итоговые метрики на Test, %")
        table(["Метод","k","Accuracy","Precision","Recall","F1"],[[("E5" if r["method"]=="baseline" else "SetFit"),r["shots"],*[pct(r[k]) for k in ("accuracy","precision","recall","f1")]] for r in sorted(rows,key=lambda a:(a["shots"],a["method"]))],[3.3,1.3,3,3,2.9,3],12)
        pic("comparison.png","Рисунок 3 – Зависимость метрик от числа примеров на класс",15.5)
        paired=[(n,m["setfit",n]["f1"]-m["baseline",n]["f1"]) for n in SHOTS if ("baseline",n) in m and ("setfit",n) in m]
        if paired:
            p("Изменение Macro F1 после дообучения (SetFit минус исходная E5), в процентных пунктах: "+"; ".join(f"{n} прим. – "+f"{100*delta:+.2f}".replace(".",",") for n,delta in paired)+". Положительное значение соответствует улучшению качества, отрицательное – ухудшению.")
        b=max(rows,key=lambda r:r["f1"])
        p(f'Наибольший наблюдаемый Macro F1 составил {pct(b["f1"])} % ({b["method"]}, k = {b["shots"]}); Accuracy – {pct(b["accuracy"])} %. Различия подтверждаются только в рамках данного запуска. Для вывода об устойчивом эффекте необходимо повторить серию на других seed и оценить разброс метрик.')
        caption("Таблица 6 – Измеренное время обучения головы / SetFit и головы, с")
        table(["k","Исходная E5","SetFit"],[[n,fl(m["baseline",n]["train_seconds"]) if ("baseline",n) in m else "–",fl(m["setfit",n]["train_seconds"]) if ("setfit",n) in m else "–"] for n in SHOTS],[4.5,6,6],12)
        enc=read("baseline_encoding.json",{})
        if enc:p(f'Исходные эмбеддинги 704 обучающих текстов рассчитаны один раз за {fl(enc["train_704_seconds"])} с, тестовых – за {fl(enc["test_seconds"])} с. Время в таблице для E5 не включает это общее кодирование; SetFit включает контрастивное дообучение, кодирование обучающих текстов и обучение головы, но не загрузку весов и тестовое кодирование.')
        h("4.3 Анализ ошибок",2)
        p("В матрицах ошибок строки соответствуют истинным темам, столбцы – предсказанным. Главная диагональ показывает правильные классификации. Ниже рассмотрены модели на максимальной доступной подвыборке; матрицы для остальных конфигураций сохранены в каталоге результатов.")
        k=max(r["shots"] for r in rows)
        for method,num in [("baseline",4),("setfit",5)]:
            r=m.get((method,k))
            if not r:continue
            pic(f"{method}_{k}/confusion.png",f"Рисунок {num} – Матрица ошибок {method}, k = {k}",14.3)
            mat=r["matrix"];off=sorted([(mat[i][j],i,j) for i in range(11) for j in range(11) if i!=j],reverse=True)[:3]
            desc="; ".join(f"{RU[i]} → {RU[j]}: {v}" for v,i,j in off if v)
            p(f'Ошибок: {r["test_n"]-sum(mat[i][i] for i in range(11))} из {r["test_n"]}. Частые направления ошибок: {desc or "нет"}. Тематическое пересечение новостей (например, общественные и политические события) может вызывать ошибки, особенно при усечении текста.')
            pred=source/f"{method}_{k}"/"predictions.csv"
            if pred.exists():
                with pred.open(encoding="utf-8-sig") as f: bad=[r for r in csv.DictReader(f) if r["true"]!=r["pred"]]
                if bad:
                    ex=max(bad,key=lambda r:float(r["confidence"]))
                    p(f'Пример ошибки: истинный класс «{RU[CLASSES.index(ex["true"])]}», прогноз «{RU[CLASSES.index(ex["pred"])]}», вероятность прогноза {pct(float(ex["confidence"]))} %. Начало новости: «{ex["text_excerpt"][:140]}…». Наибольшая из предсказанных вероятностей не гарантирует правильность ответа.')
    else:p("Метрики еще не рассчитаны. Для их получения необходимо выполнить обучение и оценку; фиктивные данные не используются.")
    h("4.4 Проверка программных функций",2)
    p("В модуле test_data.py предусмотрены тесты удаления повторных текстов и конфликтных меток, исключения пересечения Train/Test, вложенности few-shot выборок и вычисления метрик для идеальных предсказаний. В каталоге результатов доступны manifest.json, comparison.csv и CSV с прогнозами. Они позволяют воспроизвести сравнение и проверить итоговые метрики.")
    ex=read("example.json",{})
    if ex:
        h("4.5 Классификация отдельного текста",2)
        p("Для функциональной проверки использована составленная вручную новость: «"+ex["text"]+"». Ожидаемая тема: "+ex["expected"]+".")
        caption("Таблица 7 – Три наиболее вероятных класса")
        table(["Модель","Класс","Вероятность, %"],[[k,n,pct(v)] for k,rs in ex["predictions"].items() for n,v in rs],[4.5,7,5],12)
        p("Результат получен путем загрузки сохраненного энкодера и головы. Один составленный пример проверяет работу инференса, но не является дополнительной оценкой качества.")
    h("5 Выводы")
    p("Разработана система классификации русскоязычных новостей с исходными эмбеддингами E5 и контрастивным дообучением SetFit. Реализованы разведочный анализ, очистка данных, построение вложенных обучающих подвыборок, независимое тестирование, сохранение моделей и отчетных материалов.")
    if rows:
        paired=[(n,m["setfit",n]["f1"]-m["baseline",n]["f1"]) for n in SHOTS if ("baseline",n) in m and ("setfit",n) in m]
        if paired:p(f'Из {len(paired)} сопоставленных объемов SetFit улучшил Macro F1 для {sum(v>0 for _,v in paired)} из них, ухудшил для {sum(v<0 for _,v in paired)}. Максимальное изменение составило {fl(100*max(v for _,v in paired))} п.п., минимальное – {fl(100*min(v for _,v in paired))} п.п. Контрастивная настройка не гарантирует улучшения при любом количестве примеров; ее эффект зависит от режима обучения и информативности текстов.')
        if cfg.get("max_steps",-1)>0:p("В сокращенной серии использован ограниченный бюджет оптимизации, поэтому выводы не следует переносить на полноценное дообучение. Развитие исследования предполагает увеличение длины контекста, числа шагов и объема Test, повторение с несколькими seed и анализ устойчивости.")
    h("6 Использованные источники")
    for x in ["1. Rus News Classifier. Hugging Face Datasets. URL: https://huggingface.co/datasets/data-silence/rus_news_classifier.","2. Multilingual E5-small. Model card. URL: https://huggingface.co/intfloat/multilingual-e5-small.","3. Tunstall L. et al. Efficient Few-Shot Learning Without Prompts. 2022. URL: https://arxiv.org/abs/2209.11055.","4. Hugging Face. SetFit documentation (Trainer, sampling strategies). URL: https://huggingface.co/docs/setfit/.","5. Scikit-learn. LogisticRegression и метрики классификации. URL: https://scikit-learn.org/stable/."]:p(x,WD_ALIGN_PARAGRAPH.LEFT,indent=False)
    d.save(target);print(f"Отчет сохранен: {target}")

if __name__=="__main__":build(sys.argv[1],sys.argv[2])
