# Audit (Flask)

Funksionon si Google Forms/Sheets: Ndërtim i pyetësorit (Parametra), **Formulari (kryesor)** për plotësim dhe **Analitika** me grafiqe. Raportet me kërkim/filtrim.

## Çfarë përfshihet
- Homepage `(/)` -> ridrejtim te `Formulari`
- Pyetje: Shkallë (4), Po/Në proces/Jo me pilla ✓, Numerike (penalitet)
- **Foto (5) + Video (1) për çdo pyetje**
- Koment i auditorit + Përgjigje e menaxherit për çdo pyetje
- Komente/Foto/Video edhe sipas seksionit (opsionale, të brendshme)
- Koha (fillim/fund) + kohëzgjatja në Analitikë/Raporte
- Grafiku me fallback CSS nëse Chart.js s'ngarkohet
- Raportet: kërkim, filtrim datash, eksport CSV

## Si të niset
```bash
cd audit_app
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Hap `http://localhost:5001`.

## Shënim për DB
Nëse ke punuar me versione më të vjetra të DB-së, mund të duhet migrim manual (shto kolonat e reja).
Më e thjeshta:
```powershell
Remove-Item .\audit.db -Force
python app.py
```
