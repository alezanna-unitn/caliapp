from new import app, db, Course, Lesson, SpecialClosure
from datetime import datetime, date, timedelta

def to_date(d):
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    raise ValueError("Expected date or datetime")

def remove_duplicates():
    courses = Course.query.all()
    seen_titles = set()
    for course in courses:
        if course.title in seen_titles:
            db.session.delete(course)
            print(f"Rimosso corso duplicato: {course.title}")
        else:
            seen_titles.add(course.title)

    lessons = Lesson.query.order_by(Lesson.course_id, Lesson.starts_at).all()
    seen_lessons = set()
    for lesson in lessons:
        key = (lesson.course_id, lesson.starts_at)
        if key in seen_lessons:
            db.session.delete(lesson)
            print(f"Rimossa lezione duplicata: corso_id={lesson.course_id}, starts_at={lesson.starts_at}")
        else:
            seen_lessons.add(key)

    db.session.commit()

# giorni festivi
holidays = {
    datetime.strptime(s, "%Y-%m-%d").date()
    for s in [
        "2025-01-01",
        "2025-04-25",
        "2025-05-01",
        "2025-12-25",
        "2025-12-26",
    ]
}

course_schedules = {
    "Calisthenics": {
        "weekdays": [0, 2, 3],  # lunedì, mercoledì, giovedì
        "times": [("18:00", 90), ("19:45", 90)]
    },
    "Caliyoga": {
        "weekdays": [4],        # venerdì
        "times": [("17:45", 60)]
    },
    "Calibimbi": {
        "weekdays": [4],        # venerdì
        "times": [("16:30", 60)]
    }
}

def create_courses():
    courses_data = [
        ("Calisthenics", 1.5),
        ("Caliyoga", 1),
        ("Calibimbi", 1),
        ("Mobility", 1)
    ]

    for title, cost in courses_data:
        course = Course.query.filter_by(title=title).first()
        if course:
            if getattr(course, "cost_credits", None) != cost:
                course.cost_credits = cost
                db.session.commit()
            continue
        new_course = Course(title=title, cost_credits=cost)
        db.session.add(new_course)
        db.session.commit()
        print(f"Creato corso '{title}' con cost_credits={cost}")

def sync_course_slots_for_year(course_title, weekdays, times, year, capacity=None):
    course = Course.query.filter_by(title=course_title).first()
    if not course:
        print(f"Errore: devi prima creare il corso {course_title}!")
        return

    # --- Capacità automatica ---
    if course_title.lower() == "calisthenics":
        auto_capacity = 8
    else:
        auto_capacity = 12

    # Se capacity NON è passato alla funzione, usa quello automatico
    if capacity is None:
        capacity = auto_capacity
    # Se lato chiamata passi capacity=qualcosa, viene mantenuto (flessibile)

    start_date = date(year, 1, 1)
    end_date = date(year, 12, 31)
    special_closures = {to_date(sc.date) for sc in SpecialClosure.query.all()}

    desired_dates = set()
    d = start_date
    while d <= end_date:
        if d.weekday() in weekdays and d not in holidays and d not in special_closures:
            desired_dates.add(d)
        d += timedelta(days=1)

    year_start_dt = datetime(year, 1, 1)
    year_end_dt = datetime(year, 12, 31, 23, 59, 59)
    lessons = Lesson.query.filter(
        Lesson.course_id == course.id,
        Lesson.starts_at >= year_start_dt,
        Lesson.starts_at <= year_end_dt
    ).all()

    # Rimuovo lezioni non desiderate
    for lesson in lessons:
        if lesson.starts_at.date() not in desired_dates:
            db.session.delete(lesson)

    added = 0
    for d in sorted(desired_dates):
        for time_str, duration in times:
            lesson_datetime = datetime.strptime(f"{d.isoformat()} {time_str}", "%Y-%m-%d %H:%M")
            exists = Lesson.query.filter_by(course_id=course.id, starts_at=lesson_datetime).first()
            if not exists:
                lesson = Lesson(
                    course_id=course.id,
                    starts_at=lesson_datetime,
                    duration_minutes=duration,
                    capacity=capacity  # <-- capacità già corretta
                )
                db.session.add(lesson)
                added += 1

    db.session.commit()
    print(f"{course_title} {year}: aggiunte {added} lezioni con capacità {capacity}.")


def sync_all_courses_for_year(year):
    create_courses()
    sync_course_slots_for_year("Calisthenics", course_schedules["Calisthenics"]["weekdays"], course_schedules["Calisthenics"]["times"], year)
    sync_course_slots_for_year("Caliyoga", course_schedules["Caliyoga"]["weekdays"], course_schedules["Caliyoga"]["times"], year)
    sync_course_slots_for_year("Calibimbi", course_schedules["Calibimbi"]["weekdays"], course_schedules["Calibimbi"]["times"], year)

if __name__ == "__main__":
    with app.app_context():
        # clear special closures for demo
        SpecialClosure.query.delete()
        db.session.commit()

        # esempio di chiusura
        sc_date = date(2025, 11, 17)
        if not SpecialClosure.query.filter_by(date=sc_date).first():
            sc = SpecialClosure(date=sc_date, reason="Evento interno")
            db.session.add(sc)
            db.session.commit()
            print(f"Aggiunta chiusura speciale: {sc_date}")

        remove_duplicates()
        sync_all_courses_for_year(2025)
        print("Popolamento del database completato.")
