# Fiber Field Manager — ধাপ ১

লগইন + রোল (technician / admin / root) + OpenStreetMap ম্যাপে TJ, কাস্টমার ও OLT যোগ।

## চালানোর নিয়ম (VS Code টার্মিনালে)

```bash
# ১) ভার্চুয়াল এনভায়রনমেন্ট
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux / Mac

# ২) প্যাকেজ ইনস্টল
pip install -r requirements.txt

# ৩) ডাটাবেস ও root ইউজার তৈরি (একবারই)
flask --app app init-db --password আপনার_পাসওয়ার্ড

# ৪) সার্ভার চালু
python app.py
```

ব্রাউজারে খুলুন: http://127.0.0.1:5000  
লগইন: ইউজারনেম `root`, পাসওয়ার্ড আপনার দেওয়াটি (না দিলে `admin123`)।

## কী কী করা যাবে

- ম্যাপে ক্লিক → পপআপে **TJ বক্স** (ডিফল্ট) / **কাস্টমার** / **OLT** বাছাই → নাম দিয়ে সেভ
- TJ: পোর্ট 2/4/6/8/Bamboo, স্প্লিটার None/1:4/1:8/1:16/1:32/1:64
- পিন ড্র্যাগ করে লোকেশন ঠিক করা (অটো সেভ)
- "আমার লোকেশন" বাটন (GPS)
- root: ইউজার যোগ, রোল বদলানো, নিষ্ক্রিয় করা (`/admin/users`)
- admin/root: কাজের লগ (`/admin/log`) ও পয়েন্ট মুছতে পারা

## ফোল্ডার

```
app.py            অ্যাপ শুরু + init-db কমান্ড
config.py         সেটিংস (SECRET_KEY, DATABASE_URL, ম্যাপের কেন্দ্র)
models.py         সব টেবিল (ধাপ ২-এর FiberLink, CoreAllocation আগে থেকেই আছে)
utils.py          ১২ কালার, TJ/স্প্লিটার তালিকা
routes/           auth.py, nodes.py, admin.py
templates/        HTML
static/           css, js/map.js
```

## পরে করবেন

- `config.py` বা environment-এ `SECRET_KEY` বদলান
- ম্যাপের শুরুর অবস্থান `config.py` এর `MAP_CENTER` এ নিজের এলাকার lat/lng দিন
- মোবাইলে GPS চালাতে HTTPS লাগবে (ডেপ্লয়ের সময়)
- PostgreSQL ব্যবহার: `DATABASE_URL=postgresql://user:pass@localhost/fiber` সেট করে `pip install psycopg2-binary`
