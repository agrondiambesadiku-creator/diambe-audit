# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import uuid
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, jsonify, send_from_directory, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

def create_app():
    app = Flask(__name__, instance_relative_config=True)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret")
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(BASE_DIR, "audit.db")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["UPLOAD_FOLDER"] = os.path.join(app.instance_path, "uploads")
    app.config["MAX_CONTENT_LENGTH"] = 512 * 1024 * 1024  # 512MB
    
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    db.init_app(app)

    # Jinja helpers
    import json as _json
    app.jinja_env.filters['loads'] = lambda s: (_json.loads(s) if s else {}) if isinstance(s, str) else (s or {})
    def _duration(start, end):
        try:
            delta = (end - start)
            if isinstance(delta, timedelta):
                total = int(delta.total_seconds())
                h, rem = divmod(total, 3600)
                m, _ = divmod(rem, 60)
                return f"{h:02d}:{m:02d}"
        except Exception:
            pass
        return ""
    app.jinja_env.filters['duration'] = _duration
    app.jinja_env.filters['dt'] = lambda d: d.strftime('%Y-%m-%d %H:%M') if d else ''
    app.jinja_env.globals.update(SectionNote=None, Upload=None)  # will update after class defs

    with app.app_context():
        db.create_all()

    register_routes(app)
    # update globals now that models exist
    app.jinja_env.globals.update(SectionNote=SectionNote, Upload=Upload)
    return app

db = SQLAlchemy()

# --- Models ---
class Survey(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False, default="Audit")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    settings_json = db.Column(db.Text, default="{}")
    categories = db.relationship("Category", backref="survey", cascade="all, delete-orphan", order_by="Category.order")

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    survey_id = db.Column(db.Integer, db.ForeignKey("survey.id"), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    order = db.Column(db.Integer, default=0)
    questions = db.relationship("Question", backref="category", cascade="all, delete-orphan", order_by="Question.order")

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False, index=True)
    text = db.Column(db.String(500), nullable=False)
    order = db.Column(db.Integer, default=0)
    qtype = db.Column(db.String(40), nullable=False)  # SCALE4 | NUMERIC_PENALTY | YES_NO_PROC
    weight = db.Column(db.Float, default=0.0)         # "Pesha"
    config_json = db.Column(db.Text, default="{}")

class Response(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    survey_id = db.Column(db.Integer, db.ForeignKey("survey.id"), index=True, nullable=False)
    market_name = db.Column(db.String(200))
    manager_name = db.Column(db.String(200))
    auditor_name = db.Column(db.String(200))
    started_at = db.Column(db.DateTime, default=datetime.utcnow)
    finished_at = db.Column(db.DateTime, nullable=True)
    answers = db.relationship("Answer", backref="response", cascade="all, delete-orphan")
    files = db.relationship("Upload", backref="response", cascade="all, delete-orphan")

class Answer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    response_id = db.Column(db.Integer, db.ForeignKey("response.id"), index=True, nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), index=True, nullable=False)
    value = db.Column(db.String(200))
    score = db.Column(db.Float, default=0.0)
    comment = db.Column(db.Text)
    manager_reply = db.Column(db.Text)

class Upload(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    response_id = db.Column(db.Integer, db.ForeignKey("response.id"), index=True, nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), index=True, nullable=True)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), index=True, nullable=True)
    kind = db.Column(db.String(20))  # image | video
    filename = db.Column(db.String(400))
    url_path = db.Column(db.String(400))  # served path

class SectionNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    response_id = db.Column(db.Integer, db.ForeignKey("response.id"), index=True, nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), index=True, nullable=False)
    comment = db.Column(db.Text)  # vÃ«rejtje/arsyetim

# --- Helpers ---
def compute_question_score(question: Question, raw_value: str) -> float:
    import json as _json
    cfg = {}
    if question.config_json:
        try:
            cfg = _json.loads(question.config_json)
        except Exception:
            cfg = {}
    w = question.weight or 0.0

    if question.qtype == "SCALE4":
        try:
            idx = int(raw_value)
        except Exception:
            idx = 3
        scale_points = [1.0, 0.75, 0.5, 0.0]
        return w * scale_points[idx if 0 <= idx < 4 else 3]

    if question.qtype == "YES_NO_PROC":
        cy = float(cfg.get("coef_yes", 1))
        cp = float(cfg.get("coef_proc", 0.5))
        cn = float(cfg.get("coef_no", 0))
        return w * {"yes": cy, "proc": cp, "no": cn}.get(str(raw_value), 0)

    if question.qtype == "NUMERIC_PENALTY":
        p = float(cfg.get("penalty_per_unit", 0.2))
        try:
            units = max(0.0, float(raw_value))
        except Exception:
            units = 0.0
        score = max(0.0, w * (1.0 - p * units))
        return score

    return 0.0

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in {"png", "jpg", "jpeg", "webp", "mp4", "mov", "avi", "mkv"}

# --- Routes ---
def register_routes(app: Flask):

    @app.get("/")
    def home():
        survey = Survey.query.order_by(Survey.id.desc()).first()
        if survey:
            return redirect(url_for('form_view', survey_id=survey.id))
        return redirect(url_for('builder'))

    # --- Builder (Parametra) ---
    @app.get("/builder")
    def builder():
        survey = Survey.query.order_by(Survey.id.desc()).first()
        if not survey:
            survey = Survey(title="Audit")
            db.session.add(survey); db.session.commit()
        return render_template("builder.html", survey=survey)

    @app.post("/builder/category")
    def add_category():
        survey_id = int(request.form["survey_id"])
        name = request.form["name"].strip()
        last = Category.query.filter_by(survey_id=survey_id).order_by(Category.order.desc()).first()
        order = (last.order + 1) if last else 1
        c = Category(survey_id=survey_id, name=name, order=order)
        db.session.add(c); db.session.commit()
        flash("Kategoria u shtua.", "success")
        return redirect(url_for("builder"))

    @app.post("/builder/category/<int:cid>/delete")
    def delete_category(cid:int):
        Category.query.filter_by(id=cid).delete()
        db.session.commit()
        flash("Kategoria u fshi.", "success")
        return redirect(url_for("builder"))

    @app.post("/builder/category/<int:cid>/update")
    def update_category(cid:int):
        c = Category.query.get_or_404(cid)
        c.name = request.form.get("name", c.name).strip() or c.name
        db.session.commit()
        flash("Kategoria u pÃ«rditÃ«sua.", "success")
        return redirect(url_for("builder"))

    @app.post("/builder/question")
    def add_question():
        category_id = int(request.form["category_id"])
        text = request.form["text"].strip()
        qtype = request.form["qtype"]
        weight = float(request.form.get("weight", "0") or 0)
        last = Question.query.filter_by(category_id=category_id).order_by(Question.order.desc()).first()
        order = (last.order + 1) if last else 1

        import json
        cfg = {}
        if qtype == "YES_NO_PROC":
            cfg = {
                "coef_yes": float(request.form.get("coef_yes", "1")),
                "coef_proc": float(request.form.get("coef_proc", "0.5")),
                "coef_no": float(request.form.get("coef_no", "0")),
            }
        elif qtype == "NUMERIC_PENALTY":
            cfg = {"penalty_per_unit": float(request.form.get("penalty_per_unit", "0.2"))}
        q = Question(category_id=category_id, text=text, qtype=qtype, weight=weight, order=order, config_json=json.dumps(cfg))
        db.session.add(q); db.session.commit()
        flash("Pyetja u shtua.", "success")
        return redirect(url_for("builder"))

    @app.post("/builder/question/<int:qid>/delete")
    def delete_question(qid):
        Question.query.filter_by(id=qid).delete()
        db.session.commit()
        flash("Pyetja u fshi.", "success")
        return redirect(url_for("builder"))

    @app.post("/builder/question/<int:qid>/update")
    def update_question(qid:int):
        q = Question.query.get_or_404(qid)
        q.text = request.form.get("text", q.text).strip() or q.text
        q.weight = float(request.form.get("weight", q.weight) or q.weight)
        import json
        if q.qtype == "YES_NO_PROC":
            cfg = json.loads(q.config_json or "{}")
            cfg["coef_yes"] = float(request.form.get("coef_yes", cfg.get("coef_yes", 1)))
            cfg["coef_proc"] = float(request.form.get("coef_proc", cfg.get("coef_proc", 0.5)))
            cfg["coef_no"] = float(request.form.get("coef_no", cfg.get("coef_no", 0)))
            q.config_json = json.dumps(cfg)
        elif q.qtype == "NUMERIC_PENALTY":
            cfg = json.loads(q.config_json or "{}")
            cfg["penalty_per_unit"] = float(request.form.get("penalty_per_unit", cfg.get("penalty_per_unit", 0.2)))
            q.config_json = json.dumps(cfg)
        db.session.commit()
        flash("Pyetja u pÃ«rditÃ«sua.", "success")
        return redirect(url_for("builder"))

    # --- Public link to fill audit ---
    @app.get("/form/<int:survey_id>")
    def form_view(survey_id):
        survey = Survey.query.get_or_404(survey_id)
        return render_template("form.html", survey=survey)

    @app.post("/submit/<int:survey_id>")
    def submit(survey_id):
        survey = Survey.query.get_or_404(survey_id)
        resp = Response(
            survey_id=survey.id,
            market_name=request.form.get("market_name", ""),
            manager_name=request.form.get("manager_name", ""),
            auditor_name=request.form.get("auditor_name", ""),
            started_at=datetime.fromisoformat(request.form.get('started_at') or datetime.utcnow().isoformat()),
            finished_at=datetime.fromisoformat(request.form.get('finished_at') or datetime.utcnow().isoformat()),
        )
        db.session.add(resp); db.session.flush()

        # answers & per-question media
        for q in Question.query.join(Category).filter(Category.survey_id == survey.id).all():
            field = f"q_{q.id}"
            raw = request.form.get(field, "")
            comment = request.form.get(f"c_{q.id}", "")
            mreply = request.form.get(f"mr_{q.id}", "")
            score = compute_question_score(q, raw)
            ans = Answer(response_id=resp.id, question_id=q.id, value=str(raw), score=score, comment=comment, manager_reply=mreply)
            db.session.add(ans)

            # per-question: up to 5 images + 1 video
            from flask import current_app
            images = request.files.getlist(f"qimg_{q.id}")
            saved = 0
            for f in images:
                if f and allowed_file(f.filename) and saved < 5:
                    fname = secure_filename(f"{uuid.uuid4().hex}_{f.filename}")
                    f.save(os.path.join(current_app.config["UPLOAD_FOLDER"], fname))
                    db.session.add(Upload(response_id=resp.id, category_id=q.category_id, question_id=q.id, kind="image", filename=fname, url_path=url_for("uploaded_file", filename=fname)))
                    saved += 1

            fvid = request.files.get(f"qvid_{q.id}")
            if fvid and allowed_file(fvid.filename):
                fname = secure_filename(f"{uuid.uuid4().hex}_{fvid.filename}")
                fvid.save(os.path.join(current_app.config["UPLOAD_FOLDER"], fname))
                db.session.add(Upload(response_id=resp.id, category_id=q.category_id, question_id=q.id, kind="video", filename=fname, url_path=url_for("uploaded_file", filename=fname)))

        # per-section optional notes & media (kept internal)
        from flask import current_app
        for cat in survey.categories:
            note = request.form.get(f"section_comment_{cat.id}", "").strip()
            if note:
                db.session.add(SectionNote(response_id=resp.id, category_id=cat.id, comment=note))
            imgs = request.files.getlist(f"section_images_{cat.id}")
            s = 0
            for f in imgs:
                if f and allowed_file(f.filename) and s < 3:
                    fname = secure_filename(f"{uuid.uuid4().hex}_{f.filename}")
                    f.save(os.path.join(current_app.config["UPLOAD_FOLDER"], fname))
                    db.session.add(Upload(response_id=resp.id, category_id=cat.id, kind="image", filename=fname, url_path=url_for("uploaded_file", filename=fname)))
                    s += 1
            v = request.files.get(f"section_video_{cat.id}")
            if v and allowed_file(v.filename):
                fname = secure_filename(f"{uuid.uuid4().hex}_{v.filename}")
                v.save(os.path.join(current_app.config["UPLOAD_FOLDER"], fname))
                db.session.add(Upload(response_id=resp.id, category_id=cat.id, kind="video", filename=fname, url_path=url_for("uploaded_file", filename=fname)))

        db.session.commit()
        flash("Raporti u dÃ«rgua me sukses.", "success")
        return redirect(url_for("analytics", survey_id=survey.id))

    from flask import current_app
    @app.get("/uploads/<path:filename>")
    def uploaded_file(filename):
        return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)

    # --- Analytics ---
    @app.get("/analytics/<int:survey_id>")
    def analytics(survey_id):
        survey = Survey.query.get_or_404(survey_id)
        resp = Response.query.filter_by(survey_id=survey_id).order_by(Response.id.desc()).first()
        categories = survey.categories
        cat_scores = []
        if resp:
            for c in categories:
                qids = [q.id for q in c.questions]
                answers = Answer.query.filter(Answer.response_id==resp.id, Answer.question_id.in_(qids)).all()
                weight_sum = sum(q.weight for q in c.questions)
                score_sum = sum(a.score for a in answers)
                pct = (score_sum / weight_sum * 100.0) if weight_sum else 0.0
                cat_scores.append({"name": c.name, "pct": round(pct, 2)})
        return render_template("analytics.html", survey=survey, response=resp, cat_scores=cat_scores)

    # --- Reports ---
    @app.get("/reports")
    def reports():
        survey = Survey.query.order_by(Survey.id.desc()).first()
        from sqlalchemy import or_
        q = request.args.get("q","").strip()
        dfrom = request.args.get("from","").strip()
        dto = request.args.get("to","").strip()
        items = Response.query.order_by(Response.id.desc())
        if q:
            like = f"%{q}%"
            items = items.filter(or_(Response.market_name.ilike(like), Response.auditor_name.ilike(like), Response.manager_name.ilike(like)))
        def parse(d):
            try:
                return datetime.fromisoformat(d)
            except Exception:
                return None
        if dfrom:
            dt = parse(dfrom)
            if dt: items = items.filter(Response.finished_at >= dt)
        if dto:
            dt = parse(dto)
            if dt: items = items.filter(Response.finished_at <= dt)
        items = items.all()
        return render_template("reports.html", survey=survey, items=items, q=q, dfrom=dfrom, dto=dto)

    @app.get("/report/<int:rid>")
    def report_detail(rid:int):
        resp = Response.query.get_or_404(rid)
        survey = Survey.query.get(resp.survey_id)
        cats = []
        for c in survey.categories:
            qids = [q.id for q in c.questions]
            answers = Answer.query.filter(Answer.response_id==resp.id, Answer.question_id.in_(qids)).all()
            cats.append((c, answers))
        return render_template("report_detail.html", survey=survey, response=resp, cats=cats)

    @app.get("/export/csv/<int:survey_id>")
    def export_csv(survey_id:int):
        import csv, io
        survey = Survey.query.get_or_404(survey_id)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["response_id","market","manager","auditor","started_at","finished_at","duration_hh:mm","category","question_id","answer","score","auditor_comment","manager_reply"])
        resps = Response.query.filter_by(survey_id=survey_id).order_by(Response.id.asc()).all()
        for r in resps:
            dur = (r.finished_at - r.started_at) if (r.started_at and r.finished_at) else timedelta(0)
            total = int(dur.total_seconds()); h, rem = divmod(total, 3600); m, _ = divmod(rem, 60)
            for c in survey.categories:
                qids = [q.id for q in c.questions]
                ans = Answer.query.filter(Answer.response_id==r.id, Answer.question_id.in_(qids)).all()
                for a in ans:
                    writer.writerow([r.id, r.market_name, r.manager_name, r.auditor_name,
                                     r.started_at, r.finished_at, f"{h:02d}:{m:02d}", c.name, a.question_id, a.value, a.score, (a.comment or ""), (a.manager_reply or "")])
        csv_bytes = out.getvalue().encode("utf-8-sig")
        from flask import Response as FlaskResp
        return FlaskResp(csv_bytes, mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename=audit_{survey_id}.csv"})

# Entry
if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, port=5001)
# ====== EMAIL & PDF HELPERS ======
import os, base64, smtplib
from email.message import EmailMessage
from xhtml2pdf import pisa
from flask import send_file
from io import BytesIO
from PIL import Image
from datetime import datetime

# SMTP settings (edit these)
SMTP_HOST = "smtp.yourserver.com"
SMTP_PORT = 587
SMTP_USER = "no-reply@yourdomain.com"
SMTP_PASS = "YOUR_PASSWORD"

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), 'uploads')
SIG_DIR = os.path.join(UPLOAD_DIR, 'signatures')
PDF_DIR = os.path.join(UPLOAD_DIR, 'pdf')
os.makedirs(SIG_DIR, exist_ok=True)
os.makedirs(PDF_DIR, exist_ok=True)

def save_signature_base64(b64_png:str, filename:str)->str:
    if not b64_png or not b64_png.startswith('data:image'):
        return ""
    data = b64_png.split(',',1)[1]
    raw = base64.b64decode(data)
    path = os.path.join(SIG_DIR, filename)
    with open(path, 'wb') as f: f.write(raw)
    return path

def render_pdf_from_html(html:str, out_path:str):
    with open(out_path, 'wb') as f:
        pisa.CreatePDF(src=html, dest=f)

def send_email_with_attachment(to_list, subject, body, attach_path):
    if not to_list: return
    msg = EmailMessage()
    msg['From'] = SMTP_USER
    msg['To'] = ", ".join(to_list)
    msg['Subject'] = subject or "Raporti i auditimit"
    msg.set_content(body or "Bashkangjitur gjeni raportin.")
    if attach_path and os.path.exists(attach_path):
        with open(attach_path, 'rb') as f:
            data = f.read()
        msg.add_attachment(data, maintype='application', subtype='pdf', filename=os.path.basename(attach_path))
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
        s.starttls()
        s.login(SMTP_USER, SMTP_PASS)
        s.send_message(msg)

# ====== MODIFY SUBMIT ROUTE ======
    # --- pas ruajtjes së përgjigjeve ---
    signature_b64 = request.form.get("signature_data","")
    sig_path = ""
    if signature_b64:
        sig_filename = f"sig_{resp.id}.png"
        sig_path = save_signature_base64(signature_b64, sig_filename)

    # Përgatit të dhënat për PDF
    meta = {
        "date": request.form.get("rep_date",""),
        "start": request.form.get("rep_start",""),
        "end": request.form.get("rep_end",""),
        "market": request.form.get("market_name",""),
        "manager": request.form.get("manager_name",""),
        "auditor": request.form.get("auditor_name",""),
    }
    data = []
    for cat in survey.categories:
        sec = {"name": cat.name, "items":[]}
        for q in cat.questions:
            a = request.form.get(f"q_{q.id}", "")
            c = request.form.get(f"c_{q.id}", "")
            mr = request.form.get(f"mr_{q.id}", "")
            sec["items"].append({"q": q.text, "a": a, "c": c, "mr": mr})
        data.append(sec)

    html = render_template("pdf_response.html", meta=meta, data=data,
                           signature_path=sig_path if sig_path else None)
    pdf_path = os.path.join(PDF_DIR, f"report_{resp.id}.pdf")
    render_pdf_from_html(html, pdf_path)

    # Dërgo me email nëse kërkohet
    if request.form.get("send_email"):
        to_raw = request.form.get("email_to","")
        to_list = [x.strip() for x in to_raw.replace(";",",").split(",") if x.strip()]
        subject = request.form.get("email_subject","Raporti i auditimit")
        body = request.form.get("email_body","Bashkangjitur gjeni raportin.")
        try:
            send_email_with_attachment(to_list, subject, body, pdf_path)
        except Exception as e:
            app.logger.exception("Dërgimi me email dështoi: %s", e)

    # Mund të ridrejtojmë te analytics ose ofrojmë shkarkimin:
    flash("Raporti u ruajt. Mund ta shkarkosh PDF tek Raportet ose Analitika.", "success")
    return redirect(url_for("analytics", response_id=resp.id))

