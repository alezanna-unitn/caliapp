import os
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, abort, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import stripe
stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "sk_test_51SbNTGLUTLdzSrISVQpvREuQ8qYH08JRZzfqzu1JqPyFPY65X1l07BbmHMjfFAnrL2qNDMa9WBl0NCxqN8WtWlHv00cBVnU2bw")   # la tua secret key
STRIPE_PUBLIC_KEY = os.environ.get("STRIPE_PUBLIC_KEY", "pk_test_XXX")
YOUR_DOMAIN = "http://127.0.0.1:5000/"   # modifica se deployi online


# ========================
# CONFIGURAZIONE BASE
# ========================

ADMIN_REG_PASSWORD = os.environ.get("ADMIN_REG_PASSWORD", "adminSegretissima")
COACH_REG_PASSWORD = os.environ.get("COACH_REG_PASSWORD", "coachSegreto")

CREDIT_PRICE_EU = 15
PACKAGES = [
    {'label': '12 lezioni in 3 mesi (1x week)', 'credits': 18, 'price': 215},
    {'label': '18 lezioni in 3 mesi', 'credits': 27, 'price': 310},
    {'label': '24 lezioni in 3 mesi (2x week)', 'credits': 36, 'price': 390},
]

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///calisthenics.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Mail (basic demo)
app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME', 'example@gmail.com')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD', 'password')
app.config['MAIL_DEFAULT_SENDER'] = ('Calisthenics Trento', app.config['MAIL_USERNAME'])

db = SQLAlchemy(app)
mail = Mail(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"


# ========================
# MODELS
# ========================

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120))
    email = db.Column(db.String(150), unique=True)
    password_hash = db.Column(db.String(256))
    credits = db.Column(db.Integer, default=0)
    role = db.Column(db.String(30), default='corsista')
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200))
    description = db.Column(db.Text)
    coach_name = db.Column(db.String(120))
    image_filename = db.Column(db.String(200))
    cost_credits = db.Column(db.Float, default=1)
    lessons = db.relationship('Lesson', backref='course', cascade='all, delete-orphan')


class Lesson(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    starts_at = db.Column(db.DateTime)
    duration_minutes = db.Column(db.Integer, default=60)
    capacity = db.Column(db.Integer, default=20)
    spots_override = db.Column(db.Integer, nullable=True)
    bookings = db.relationship('Booking', backref='lesson', cascade='all, delete-orphan')
    waitlist_entries = db.relationship('Waitlist', backref='lesson', cascade='all, delete-orphan')

    @property
    def spots_left(self):
        if self.spots_override is not None:
            return self.spots_override
        confirmed = Booking.query.filter_by(lesson_id=self.id, status='confirmed').count()
        return max(0, self.capacity - confirmed)


class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    lesson_id = db.Column(db.Integer, db.ForeignKey('lesson.id'))
    status = db.Column(db.String(40), default='confirmed')
    user = db.relationship('User')


class Waitlist(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    lesson_id = db.Column(db.Integer, db.ForeignKey('lesson.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User')


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    message = db.Column(db.String(500))
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User')


class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    amount = db.Column(db.Float)
    type = db.Column(db.String(40))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User')


# Nota: se usi popola.py che fa riferimento a SpecialClosure, aggiungi questo modello al bisogno.
class SpecialClosure(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date)
    reason = db.Column(db.String(200))


# ========================
# LOGIN HANDLING
# ========================

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ========================
# ROUTES PUBBLICHE
# ========================

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/home")
def home():
    courses = Course.query.all()
    return render_template("home.html", courses=courses)


# ========================
# AUTH
# ========================

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].lower().strip()
        password = request.form["password"]
        role = request.form.get("role", "corsista").strip()

        if User.query.filter_by(email=email).first():
            flash("Email già registrata.")
            return redirect(url_for("register"))

        role = request.form.get("role", "corsista").strip()

        # Controllo password admin
        if role == "admin":
            admin_psw = request.form.get("admin_psw", "").strip()
            if admin_psw != ADMIN_REG_PASSWORD:
                flash("❌ Password admin errata.")
                return redirect(url_for("register"))

        # Controllo password coach
        if role == "coach":
            coach_psw = request.form.get("coach_psw", "").strip()
            if coach_psw != COACH_REG_PASSWORD:
                flash("❌ Password coach errata.")
                return redirect(url_for("register"))


        user = User(name=name, email=email, role=role, is_admin=(role == "admin"))
        user.set_password(password)

        db.session.add(user)
        db.session.commit()
        flash("Registrato correttamente.")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].lower().strip()
        password = request.form["password"]

        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user)
            flash("Login effettuato.")
            # redirect al pannello admin se è admin
            if user.is_admin:
                return redirect(url_for("admin_dashboard"))
            return redirect(url_for("dashboard"))

        flash("Credenziali errate.")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Logout effettuato.")
    return redirect(url_for("index"))


# ========================
# DASHBOARD
# ========================

@app.route("/dashboard")
@login_required
def dashboard():
    upcoming = Lesson.query.filter(Lesson.starts_at >= datetime.utcnow()).order_by(Lesson.starts_at).all()
    my_bookings = Booking.query.filter_by(user_id=current_user.id).all()
    my_waitlist = Waitlist.query.filter_by(user_id=current_user.id).all()
    my_notifications = Notification.query.filter_by(user_id=current_user.id).all()
    return render_template(
        "dashboard.html",
        upcoming=upcoming,
        my_bookings=my_bookings,
        my_waitlist=my_waitlist,
        my_notifications=my_notifications
    )


# ========================
# CORSI E LEZIONI
# ========================

@app.route("/course/<int:course_id>")
def course_view(course_id):
    c = Course.query.get_or_404(course_id)
    return render_template("course_view.html", course=c)


@app.route("/lesson/<int:lesson_id>")
def lesson_view(lesson_id):
    l = Lesson.query.get_or_404(lesson_id)

    booked = None
    on_waitlist = None
    if current_user.is_authenticated:
        booked = Booking.query.filter_by(user_id=current_user.id, lesson_id=l.id).first()
        on_waitlist = Waitlist.query.filter_by(user_id=current_user.id, lesson_id=l.id).first()

    return render_template("lesson_view.html", lesson=l, booked=booked, on_waitlist=on_waitlist)


# ========================
# PRENOTAZIONI
# ========================

@app.route("/book/<int:lesson_id>", methods=["POST"])
@login_required
def book_lesson(lesson_id):
    lesson = Lesson.query.get_or_404(lesson_id)
    cost = lesson.course.cost_credits

    if current_user.credits < cost:
        flash("Crediti insufficienti.")
        return redirect(url_for("lesson_view", lesson_id=lesson_id))

    if lesson.spots_left <= 0:
        flash("Lezione piena.")
        return redirect(url_for("lesson_view", lesson_id=lesson_id))

    current_user.credits -= cost
    booking = Booking(user_id=current_user.id, lesson_id=lesson_id)
    db.session.add(booking)
    db.session.commit()

    flash("Prenotazione effettuata.")
    return redirect(url_for("dashboard"))


@app.route("/cancel/<int:booking_id>")
@login_required
def cancel_booking(booking_id):
    b = Booking.query.get_or_404(booking_id)
    if b.user_id != current_user.id and not current_user.is_admin:
        abort(403)
    b.status = "cancelled"
    db.session.commit()
    flash("Prenotazione annullata.")
    return redirect(url_for("dashboard"))


@app.route("/join_waitlist/<int:lesson_id>", methods=["POST"])
@login_required
def join_waitlist(lesson_id):
    lesson = Lesson.query.get_or_404(lesson_id)

    if Waitlist.query.filter_by(user_id=current_user.id, lesson_id=lesson_id).first():
        flash("Sei già in lista d'attesa.")
        return redirect(url_for("lesson_view", lesson_id=lesson_id))

    entry = Waitlist(user_id=current_user.id, lesson_id=lesson_id)
    db.session.add(entry)
    db.session.commit()

    flash("Aggiunto alla lista d'attesa.")
    return redirect(url_for("dashboard"))


@app.route("/create-checkout-session", methods=["POST"])
@login_required
def create_checkout_session():
    qty = int(request.form.get("credits_qty", 0))
    if qty <= 0:
        flash("Quantità non valida.")
        return redirect(url_for("topup"))

    # Prezzo totale
    amount_eur = qty * CREDIT_PRICE_EU

    # Stripe usa i centesimi
    amount_cents = int(amount_eur * 100)

    session = stripe.checkout.Session.create(
        payment_method_types=['card'],
        mode='payment',

        line_items=[{
            "price_data": {
                "currency": "eur",
                "product_data": {
                    "name": f"Ricarica {qty} crediti",
                },
                "unit_amount": amount_cents,
            },
            "quantity": 1,
        }],

        success_url=f"{YOUR_DOMAIN}/payment_success?session_id={{CHECKOUT_SESSION_ID}}&qty={qty}",
        cancel_url=f"{YOUR_DOMAIN}/payment_cancel",
    )

    return redirect(session.url, code=303)

@app.route("/payment_success")
@login_required
def payment_success():
    session_id = request.args.get("session_id")
    qty = int(request.args.get("qty", 0))

    session = stripe.checkout.Session.retrieve(session_id)

    if session.payment_status == "paid":
        # accredita crediti
        current_user.credits += qty

        t = Transaction(
            user_id=current_user.id,
            amount=qty,
            type="stripe_topup"
        )
        db.session.add(t)
        db.session.commit()

        flash(f"Pagamento completato! Hai ricevuto {qty} crediti.")
    else:
        flash("Pagamento non verificato.")

    return redirect(url_for("dashboard"))

@app.route("/payment_cancel")
@login_required
def payment_cancel():
    flash("Pagamento annullato.")
    return redirect(url_for("topup"))


# ========================
# TOPUP CREDITI
# ========================

"""
@app.route("/topup", methods=["GET", "POST"])
@login_required
def topup():
    if request.method == "POST":
        qty = int(request.form.get("credits_qty", 0))
        current_user.credits += qty
        db.session.commit()
        flash(f"Aggiunti {qty} crediti.")
        return redirect(url_for("dashboard"))

    return render_template("topup.html", packages=PACKAGES, price=CREDIT_PRICE_EU)
"""

@app.route("/topup", methods=["GET"])
@login_required
def topup():
    return render_template("topup.html", packages=PACKAGES, price=CREDIT_PRICE_EU)


# ========================
# CALENDARIO
# ========================

@app.route("/calendar")
@login_required
def calendar_view():
    lessons = Lesson.query.order_by(Lesson.starts_at).all()
    return render_template("calendar.html", lessons=lessons)


# ========================
# ADMIN
# ========================

def admin_required():
    if not current_user.is_authenticated or not current_user.is_admin:
        abort(403)


@app.route("/admin/courses")
@login_required
def admin_courses():
    admin_required()
    courses = Course.query.all()
    return render_template("admin/courses.html", courses=courses)


@app.route("/admin/course/create", methods=["GET", "POST"])
@login_required
def admin_create_course():
    admin_required()
    if request.method == "POST":
        title = request.form["title"]
        desc = request.form["description"]
        coach = request.form["coach"]
        cost = float(request.form["cost"])
        img = request.files.get("image")

        filename = None
        if img and img.filename:
            filename = secure_filename(img.filename)
            img.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        course = Course(title=title, description=desc, coach_name=coach, cost_credits=cost, image_filename=filename)
        db.session.add(course)
        db.session.commit()

        flash("Corso creato.")
        return redirect(url_for("admin_courses"))

    return render_template("admin/course_create.html")


@app.route("/admin/course/edit/<int:course_id>", methods=["GET", "POST"])
@login_required
def admin_edit_course(course_id):
    admin_required()
    course = Course.query.get_or_404(course_id)
    if request.method == "POST":
        course.title = request.form["title"]
        course.description = request.form["description"]
        course.coach_name = request.form["coach"]
        course.cost_credits = float(request.form["cost"])

        img = request.files.get("image")
        if img and img.filename:
            filename = secure_filename(img.filename)
            img.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            course.image_filename = filename

        db.session.commit()
        flash("Corso aggiornato.")
        return redirect(url_for("admin_courses"))

    return render_template("admin/course_edit.html", course=course)


@app.route("/admin/course/delete/<int:course_id>", methods=["POST"])
@login_required
def admin_delete_course(course_id):
    admin_required()
    c = Course.query.get_or_404(course_id)
    db.session.delete(c)
    db.session.commit()
    flash("Corso eliminato.")
    return redirect(url_for("admin_courses"))


@app.route("/admin/course/<int:course_id>/lessons")
@login_required
def admin_lessons_list(course_id):
    admin_required()
    course = Course.query.get_or_404(course_id)
    lessons = Lesson.query.filter_by(course_id=course_id).all()
    return render_template("admin/lessons_list.html", course=course, lessons=lessons)


@app.route("/admin/lesson/create/<int:course_id>", methods=["GET", "POST"])
@login_required
def admin_create_lesson(course_id):
    admin_required()
    if request.method == "POST":
        dt = datetime.fromisoformat(request.form["starts_at"])
        duration = int(request.form["duration"])
        capacity = int(request.form["capacity"])

        lesson = Lesson(course_id=course_id, starts_at=dt, duration_minutes=duration, capacity=capacity)
        db.session.add(lesson)
        db.session.commit()

        flash("Lezione creata.")
        return redirect(url_for("admin_lessons_list", course_id=course_id))

    return render_template("admin/lesson_create.html")


@app.route("/admin/lesson/edit/<int:lesson_id>", methods=["GET", "POST"])
@login_required
def admin_edit_lesson(lesson_id):
    admin_required()
    lesson = Lesson.query.get_or_404(lesson_id)
    if request.method == "POST":
        lesson.starts_at = datetime.fromisoformat(request.form["starts_at"])
        lesson.duration_minutes = int(request.form["duration"])
        lesson.capacity = int(request.form["capacity"])
        val = request.form.get("spots_override")
        lesson.spots_override = int(val) if val not in ("", None) else None
        
        db.session.commit()
        flash("Lezione aggiornata.")
        return redirect(url_for("admin_lessons_list", course_id=lesson.course_id))

    return render_template("admin/lesson_edit.html", lesson=lesson)


@app.route("/admin/lesson/delete/<int:lesson_id>", methods=["POST"])
@login_required
def admin_delete_lesson(lesson_id):
    admin_required()
    lesson = Lesson.query.get_or_404(lesson_id)
    db.session.delete(lesson)
    db.session.commit()
    flash("Lezione eliminata.")
    return redirect(url_for("admin_courses"))


# ------------------------
# NUOVE ROTTE ADMIN AGGIUNTE
# ------------------------

@app.route("/admin")
@login_required
def admin_dashboard():
    admin_required()
    users_count = User.query.count()
    lessons_count = Lesson.query.count()
    bookings_count = Booking.query.count()
    waitlist_count = Waitlist.query.count()
    # fornire qualche elenco utile per la dashboard
    recent_users = User.query.order_by(User.created_at.desc()).limit(8).all()
    recent_waitlist = Waitlist.query.order_by(Waitlist.created_at.desc()).limit(8).all()
    return render_template(
        "admin/dashboard.html",
        users_count=users_count,
        lessons_count=lessons_count,
        bookings_count=bookings_count,
        waitlist_count=waitlist_count,
        recent_users=recent_users,
        recent_waitlist=recent_waitlist
    )


@app.route("/admin/users")
@login_required
def admin_users():
    admin_required()
    users = User.query.order_by(User.name).all()
    return render_template("admin/users.html", users=users)


@app.route("/admin/user/<int:user_id>/credits", methods=["GET", "POST"])
@login_required
def admin_edit_credits(user_id):
    admin_required()
    user = User.query.get_or_404(user_id)

    if request.method == "POST":
        # form invia "amount" che può essere positivo o negativo
        try:
            amount = int(request.form.get("amount", "0"))
        except ValueError:
            flash("Valore non valido.")
            return redirect(url_for("admin_edit_credits", user_id=user_id))

        user.credits = (user.credits or 0) + amount
        # registra transazione
        t = Transaction(user_id=user.id, amount=amount, type="admin_adjust")
        db.session.add(t)
        db.session.commit()
        flash("Crediti aggiornati.")
        return redirect(url_for("admin_users"))

    return render_template("admin/user_credits.html", user=user)


@app.route("/admin/waitlist")
@login_required
def admin_waitlist():
    admin_required()
    entries = Waitlist.query.order_by(Waitlist.created_at.desc()).all()
    return render_template("admin/waitlist_list.html", entries=entries)


@app.route("/admin/waitlist/<int:lesson_id>")
@login_required
def admin_waitlist_lesson(lesson_id):
    admin_required()
    lesson = Lesson.query.get_or_404(lesson_id)
    entries = Waitlist.query.filter_by(lesson_id=lesson_id).order_by(Waitlist.created_at.desc()).all()
    return render_template("admin/waitlist_lesson.html", lesson=lesson, entries=entries)


@app.route("/admin/bookings")
@login_required
def admin_bookings():
    admin_required()
    bookings = Booking.query.order_by(Booking.id.desc()).all()
    return render_template("admin/bookings.html", bookings=bookings)


@app.route("/admin/user/<int:user_id>/delete", methods=["POST"])
@login_required
def admin_delete_user(user_id):
    admin_required()
    u = User.query.get_or_404(user_id)
    db.session.delete(u)
    db.session.commit()
    flash("Utente eliminato.")
    return redirect(url_for("admin_users"))


@app.route("/admin/user/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
def admin_edit_user(user_id):
    admin_required()
    u = User.query.get_or_404(user_id)

    if request.method == "POST":
        u.name = request.form.get("name", u.name)
        u.email = request.form.get("email", u.email)
        # opzioni: ruolo e is_admin
        role = request.form.get("role", u.role)
        u.role = role
        u.is_admin = True if role == "admin" else False
        db.session.commit()
        flash("Utente aggiornato.")
        return redirect(url_for("admin_users"))

    return render_template("admin/user_edit.html", user=u)


# ========================
# RUN
# ========================

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(host="0.0.0.0", port=5000, debug=True)

