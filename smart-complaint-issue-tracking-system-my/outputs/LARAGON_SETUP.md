# Laragon MySQL setup

1. Start **MySQL** in Laragon.
2. Open Laragon **Database** or phpMyAdmin and create a database named `resolve desk` using `CREATE DATABASE \`resolve desk\`;`.
3. Copy `.env.example` to `.env` in this `outputs` folder.
4. For a default Laragon MySQL installation, keep these values:

```env
DB_DRIVER=mysql
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=
DB_NAME=resolve desk
```

If you configured a MySQL password, put it after `DB_PASSWORD=`. The app creates the `complaints` table and sample records automatically when it starts.

Install dependencies and run the app from the `outputs` folder:

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000/login/admin` for the administrator login.