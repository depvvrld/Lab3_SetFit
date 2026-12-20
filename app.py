"""Desktop interface for Lab 3; long operations run outside the GUI process."""
import csv, json, os, queue, subprocess, sys, threading, time, tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from PIL import Image,ImageTk

ROOT=Path(__file__).resolve().parent

def fitted_size(source_size, area_size, zoom=1.0, margin=12):
    """Fit the entire picture into the viewport while preserving its aspect ratio."""
    sw,sh=source_size
    aw,ah=area_size
    scale=min(max(1,aw-2*margin)/sw,max(1,ah-2*margin)/sh)*zoom
    return max(1,round(sw*scale)),max(1,round(sh*scale))

class App(tk.Tk):
    def __init__(self):
        super().__init__();self.title("ЛР №3 — Few-shot классификация новостей | E5 + SetFit");self.geometry("1150x790");self.minsize(890,650)
        self.configure(bg="#edf1f6");self.proc=None;self.events=queue.Queue();self.images=[];self.plot_source=None;self.plot_job=None;self.plot_zoom=1.0;self.plot_offset=[0.0,0.0];self.plot_drag=None;self.protocol("WM_DELETE_WINDOW",self.close)
        style=ttk.Style(self);style.theme_use("clam");style.configure("TFrame",background="#edf1f6");style.configure("TLabel",background="#edf1f6",font=("Segoe UI",10));style.configure("TButton",font=("Segoe UI",10),padding=7);style.configure("TNotebook.Tab",font=("Segoe UI",10),padding=(14,8));style.configure("Treeview",rowheight=27,font=("Segoe UI",10));style.configure("Treeview.Heading",font=("Segoe UI",10,"bold"));style.configure("Accent.TButton",background="#235aa5",foreground="white")
        header=tk.Frame(self,bg="#163659",padx=22,pady=17);header.pack(fill="x")
        tk.Label(header,text="Классификация русскоязычных новостей",font=("Segoe UI",19,"bold"),bg="#163659",fg="white").pack(anchor="w")
        tk.Label(header,text="Вариант 3  ·  Multilingual E5-small  ·  SetFit",font=("Segoe UI",11),bg="#163659",fg="#d9e8f7").pack(anchor="w")
        self.nb=ttk.Notebook(self);self.nb.pack(fill="both",expand=True,padx=15,pady=12)
        train=ttk.Frame(self.nb,padding=16);results=ttk.Frame(self.nb,padding=16);predict=ttk.Frame(self.nb,padding=16);logs=ttk.Frame(self.nb,padding=12)
        for tab,title in [(train,"Эксперименты"),(results,"Результаты и EDA"),(predict,"Классификация"),(logs,"Журнал")]:self.nb.add(tab,text=title)
        self.vars={k:tk.StringVar(value=v) for k,v in {"out":str(ROOT/"results"/time.strftime("run_%Y%m%d_%H%M%S")),"local_data":"","device":"auto","batch":"16","max_length":"256","epochs":"1","iterations":"4","lr":"0.00002","seed":"42","test_per_class":"100","threads":"6"}.items()}
        ttk.Label(train,text="Параметры исследования",font=("Segoe UI",15,"bold")).grid(row=0,column=0,columnspan=3,sticky="w",pady=(0,12))
        for idx,(key,label) in enumerate([("out","Каталог результатов"),("local_data","Локальные parquet (необязательно)"),("device","Устройство"),("batch","Размер пакета"),("max_length","Максимум токенов"),("epochs","Эпохи SetFit"),("iterations","Пар каждого типа на пример"),("lr","Learning rate"),("seed","Seed"),("test_per_class","Тестовых текстов на класс (0 = все)"),("threads","Потоков CPU")],1):
            ttk.Label(train,text=label).grid(row=idx,column=0,sticky="w",pady=4,padx=(0,16))
            if key=="device":w=ttk.Combobox(train,textvariable=self.vars[key],values=["auto","cuda","cpu"],state="readonly")
            else:w=ttk.Entry(train,textvariable=self.vars[key])
            w.grid(row=idx,column=1,sticky="ew",pady=4)
            if key in ("out","local_data"):ttk.Button(train,text="Обзор",command=lambda k=key:self.choose(k)).grid(row=idx,column=2,padx=6)
        train.columnconfigure(1,weight=1)
        ttk.Label(train,text="8, 16, 32, 64 примера на класс × 2 метода.\nОбучение SetFit выполняется отдельно для каждого объёма.",wraplength=800).grid(row=12,column=0,columnspan=3,sticky="w",pady=12)
        bar=ttk.Frame(train);bar.grid(row=13,columnspan=3,sticky="w")
        self.start_btn=ttk.Button(bar,text="Запустить 8 опытов",style="Accent.TButton",command=self.start);self.start_btn.pack(side="left",padx=(0,8))
        ttk.Button(bar,text="Только EDA",command=lambda:self.start(True)).pack(side="left",padx=5)
        ttk.Button(bar,text="Остановить",command=self.stop).pack(side="left",padx=5)
        self.save_models=tk.BooleanVar(value=False)
        ttk.Checkbutton(bar,text="Сохранить веса SetFit отдельно",variable=self.save_models).pack(side="left",padx=8)
        self.status=tk.StringVar(value="Готов к запуску");ttk.Label(train,textvariable=self.status).grid(row=14,columnspan=3,sticky="w",pady=8)
        self.result_dir=tk.StringVar(value=str(ROOT/"results"/"pilot") if (ROOT/"results"/"pilot").exists() else self.vars["out"].get())
        top=ttk.Frame(results);top.pack(fill="x")
        ttk.Entry(top,textvariable=self.result_dir).pack(side="left",fill="x",expand=True);ttk.Button(top,text="Каталог",command=self.select_result).pack(side="left",padx=8);ttk.Button(top,text="Обновить",command=self.refresh).pack(side="left")
        columns=("method","shots","accuracy","precision","recall","f1","seconds")
        table_frame=ttk.Frame(results);table_frame.pack(fill="x",pady=(8,6))
        self.table=ttk.Treeview(table_frame,columns=columns,show="headings",height=5)
        for k,title,width in zip(columns,["Метод","Примеров/класс","Accuracy %","Precision %","Recall %","F1 %","Обучение, с"],[130,120,105,105,105,100,125]):self.table.heading(k,text=title);self.table.column(k,width=width,anchor="center")
        table_scroll=ttk.Scrollbar(table_frame,orient="vertical",command=self.table.yview)
        self.table.configure(yscrollcommand=table_scroll.set)
        table_scroll.pack(side="right",fill="y");self.table.pack(side="left",fill="x",expand=True)
        strip=ttk.Frame(results);strip.pack(fill="x")
        self.figure=tk.StringVar(value="comparison.png");self.figbox=ttk.Combobox(strip,textvariable=self.figure,values=[],state="readonly",width=40);self.figbox.pack(side="left");self.figbox.bind("<<ComboboxSelected>>",lambda _:self.show_plot())
        ttk.Label(strip,text="Колесо: масштаб | Перетаскивание: сдвиг | Двойной щелчок: сброс").pack(side="left",padx=10)
        # A Canvas with an independent requested size lets the layout define the
        # viewport instead of allowing an enlarged image to grow the window.
        self.eda_label=ttk.Label(results,text="",wraplength=1000);self.eda_label.pack(side="bottom",anchor="w")
        self.plot=tk.Canvas(results,bg="white",highlightthickness=0,width=1,height=1)
        self.plot.pack(fill="both",expand=True,pady=(6,4))
        self.plot.bind("<Configure>",self.schedule_plot)
        self.plot.bind("<MouseWheel>",self.zoom_plot)
        self.plot.bind("<Button-4>",self.zoom_plot)
        self.plot.bind("<Button-5>",self.zoom_plot)
        self.plot.bind("<ButtonPress-1>",self.start_plot_drag)
        self.plot.bind("<B1-Motion>",self.drag_plot)
        self.plot.bind("<ButtonRelease-1>",lambda _:setattr(self,"plot_drag",None))
        self.plot.bind("<Double-Button-1>",self.reset_plot_zoom)
        ttk.Label(predict,text="Введите новость",font=("Segoe UI",14,"bold")).pack(anchor="w")
        self.news=tk.Text(predict,height=9,wrap="word",font=("Segoe UI",11));self.news.pack(fill="x",pady=8)
        f=ttk.Frame(predict);f.pack(fill="x");self.method=tk.StringVar(value="setfit");self.shots=tk.StringVar(value="64")
        ttk.Label(f,text="Модель").pack(side="left");ttk.Combobox(f,textvariable=self.method,values=["baseline","setfit"],state="readonly",width=12).pack(side="left",padx=8)
        ttk.Combobox(f,textvariable=self.shots,values=["8","16","32","64"],state="readonly",width=6).pack(side="left");ttk.Button(f,text="Определить тему",style="Accent.TButton",command=self.classify).pack(side="left",padx=10)
        self.prob=tk.Text(predict,height=12,font=("Consolas",11),state="disabled");self.prob.pack(fill="both",expand=True,pady=12)
        self.log=tk.Text(logs,wrap="word",font=("Consolas",10),bg="#142539",fg="#e4edf7",insertbackground="white");self.log.pack(fill="both",expand=True)
        self.after(120,self.tick);self.refresh()
    def choose(self,key):
        p=filedialog.askdirectory()
        if p:self.vars[key].set(p)
    def select_result(self):
        p=filedialog.askdirectory()
        if p:self.result_dir.set(p);self.refresh()
    def start(self,eda=False):
        if self.proc:return messagebox.showwarning("Выполняется","Дождитесь окончания операции.")
        try:
            v={k:x.get() for k,x in self.vars.items()}
            for k in ["seed","test_per_class","batch","max_length","epochs","iterations","threads"]:int(v[k])
            float(v["lr"])
        except ValueError:return messagebox.showerror("Ошибка","Проверьте числовые параметры.")
        if not v["out"].strip():return messagebox.showerror("Ошибка","Укажите каталог.")
        if not eda and (Path(v["out"])/"summary.json").exists():return messagebox.showerror("Ошибка","Выберите новый каталог для нового эксперимента.")
        cmd=[sys.executable,"-u",str(ROOT/("data.py" if eda else "engine.py"))]
        for k in (["out","local_data","seed","test_per_class"] if eda else v.keys()):
            if v[k]:cmd+=["--"+k.replace("_","-"),v[k]]
        if not eda and self.save_models.get():cmd.append("--save-models")
        self.result_dir.set(v["out"]);self.run(cmd,"Анализ данных" if eda else "Обучение")
    def run(self,cmd,label):
        if self.proc:return
        self.status.set(label+"…");self.start_btn.configure(state="disabled");self.nb.select(3)
        env=os.environ.copy();env["PYTHONIOENCODING"]="utf-8";env["PYTHONUNBUFFERED"]="1"
        try:self.proc=subprocess.Popen(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",env=env)
        except Exception as e:self.status.set(str(e));self.start_btn.configure(state="normal");return
        proc=self.proc
        def reader():
            lines=[]
            for line in proc.stdout:self.events.put(("log",line));lines.append(line)
            self.events.put(("done",(proc.wait(),label,"".join(lines))))
        threading.Thread(target=reader,daemon=True).start()
    def stop(self):
        if self.proc and self.proc.poll() is None:self.proc.terminate();self.status.set("Остановка…")
    def close(self):
        if self.proc and self.proc.poll() is None:
            if not messagebox.askyesno("Выход","Остановить выполняющуюся операцию?"):return
            self.proc.terminate()
        self.destroy()
    def tick(self):
        while True:
            try:kind,data=self.events.get_nowait()
            except queue.Empty:break
            if kind=="log":self.log.insert("end",data);self.log.see("end")
            else:
                code,label,raw=data;self.proc=None;self.start_btn.configure(state="normal")
                self.status.set("Завершено" if code==0 else f"Операция завершилась с кодом {code}; см. журнал")
                if label=="Прогноз" and code==0:
                    try:
                        result=json.loads(raw.split("PREDICTION_JSON:",1)[1].splitlines()[0]);self.prob.configure(state="normal");self.prob.delete("1.0","end")
                        for n,p in result:self.prob.insert("end",f"{n:20s} {100*p:6.2f}%\n")
                        self.prob.configure(state="disabled");self.nb.select(2)
                    except Exception:pass
                else:self.refresh();self.nb.select(1 if code==0 else 3)
        self.after(120,self.tick)
    def refresh(self):
        path=Path(self.result_dir.get())
        self.table.delete(*self.table.get_children())
        try:
            rows=json.loads((path/"summary.json").read_text(encoding="utf-8"))
            for r in sorted(rows,key=lambda a:(a["shots"],a["method"])):
                self.table.insert("","end",values=[r["method"],r["shots"],*[f'{100*r[k]:.2f}' for k in ("accuracy","precision","recall","f1")],f'{r["train_seconds"]:.1f}'])
        except (OSError,ValueError):pass
        plots=[str(p.relative_to(path)) for p in path.glob("*.png")]+[str(p.relative_to(path)) for p in path.glob("*/confusion.png")]
        self.figbox["values"]=plots
        if plots and self.figure.get() not in plots:self.figure.set(plots[0])
        try:
            e=json.loads((path/"eda.json").read_text(encoding="utf-8"));self.eda_label.configure(text=f'EDA: Train {e["raw_count"]["train"]}, Test {e["raw_count"]["test"]}; дубли: {sum(e["duplicates_removed"].values())}; конфликтные записи: {e["conflict_rows"]}.')
        except (OSError,ValueError):self.eda_label.configure(text="")
        self.show_plot()
    def show_plot(self):
        path=Path(self.result_dir.get())/self.figure.get()
        try:
            with Image.open(path) as im:
                # Keep the original resolution; do not repeatedly resample an
                # already downsized image when the user resizes the window.
                self.plot_source=im.convert("RGB")
        except (OSError,ValueError):
            self.plot_source=None
        self.plot_zoom=1.0
        self.plot_offset=[0.0,0.0]
        self.schedule_plot()

    def schedule_plot(self,event=None):
        # Coalesce rapid resize/drag events, rendering at most 20 times/sec.
        if self.plot_job is None:
            self.plot_job=self.after(50,self.render_plot)

    def render_plot(self):
        self.plot_job=None
        width,height=self.plot.winfo_width(),self.plot.winfo_height()
        if width<=2 or height<=2:
            return
        self.plot.delete("all")
        if self.plot_source is None:
            self.images=[]
            self.plot.create_text(width/2,height/2,text="График появится после расчёта",
                                  fill="#64748b",font=("Segoe UI",11))
            self.plot.configure(cursor="")
            return
        iw,ih=fitted_size(self.plot_source.size,(width,height),self.plot_zoom)
        # Allow panning only along dimensions that exceed the viewport.
        limit_x=max(0,(iw-width)/2)
        limit_y=max(0,(ih-height)/2)
        self.plot_offset[0]=min(limit_x,max(-limit_x,self.plot_offset[0]))
        self.plot_offset[1]=min(limit_y,max(-limit_y,self.plot_offset[1]))
        resized=self.plot_source.resize((iw,ih),Image.Resampling.LANCZOS)
        self.images=[ImageTk.PhotoImage(resized)]
        self.plot.create_image(width/2+self.plot_offset[0],height/2+self.plot_offset[1],
                               image=self.images[0],anchor="center")
        self.plot.configure(cursor="fleur" if limit_x or limit_y else "")

    def zoom_plot(self,event):
        if self.plot_source is None:return
        # Windows: delta; Linux: wheel buttons 4 and 5.
        direction=1 if getattr(event,"num",0)==4 or getattr(event,"delta",0)>0 else -1
        self.plot_zoom=max(1.0,min(3.0,self.plot_zoom*(1.15**direction)))
        if self.plot_zoom==1.0:self.plot_offset=[0.0,0.0]
        self.schedule_plot()
        return "break"

    def start_plot_drag(self,event):
        self.plot_drag=(event.x,event.y)

    def drag_plot(self,event):
        if self.plot_drag is None or self.plot_zoom<=1.0:return
        old_x,old_y=self.plot_drag
        self.plot_offset[0]+=event.x-old_x
        self.plot_offset[1]+=event.y-old_y
        self.plot_drag=(event.x,event.y)
        self.schedule_plot()

    def reset_plot_zoom(self,event=None):
        self.plot_drag=None
        self.plot_zoom=1.0
        self.plot_offset=[0.0,0.0]
        self.schedule_plot()
        return "break"
    def classify(self):
        text=self.news.get("1.0","end").strip()
        if not text:return messagebox.showwarning("Нет текста","Введите новость")
        self.run([sys.executable,str(ROOT/"predict.py"),self.result_dir.get(),self.method.get(),self.shots.get(),text],"Прогноз")

if __name__=="__main__":App().mainloop()
