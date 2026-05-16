# NexOS — OS Simulator
## طريقة التشغيل

### 1. تثبيت المكتبات (مرة واحدة فقط)
```
pip install flask psutil
```

### 2. تشغيل المشروع
```
python app.py
```

### 3. افتح المتصفح على
```
http://127.0.0.1:5000
```

---

## المميزات
- **Process Manager** — عرض وقتل الـ processes الحقيقية
- **Memory Management** — إحصائيات RAM و Swap مع visualizations
- **File System** — إنشاء/حذف/تعديل ملفات حقيقية
- **I/O Devices** — Disks, CPU Cores, Network, Battery
- **Terminal** — تيرمنال حقيقي تكتب فيه أوامر shell

## ملفات المشروع
```
os_project/
├── app.py         ← Python backend (Flask)
├── index.html     ← الواجهة الاحترافية
├── requirements.txt
└── README.md
```
