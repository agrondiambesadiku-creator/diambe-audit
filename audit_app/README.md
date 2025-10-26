# Audit (Flask)

Funksionon si Google Forms/Sheets: Ndërtim i pyetësorit (Parametra), link publik për plotësim (Formulari) dhe faqe e Analitikës me grafiqe.

## Si të niset
```bash
cd audit_app
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Pastaj hap `http://localhost:5001`.

## Ngarkimet
- Deri 5 foto (`images`) + 1 video (`video`) për çdo raport. Ruhen në `instance/uploads`.
