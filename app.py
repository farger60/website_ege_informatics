import random
from flask import Flask, render_template, request, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
import json

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///ege_site.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)



class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    task_num = db.Column(db.Integer, nullable=False)
    topic = db.Column(db.String(255), nullable=False)
    text = db.Column(db.Text, nullable=False)
    image = db.Column(db.String(255), nullable=True)
    correct_answer = db.Column(db.String(100), nullable=False)
    solution = db.Column(db.Text, nullable=False)


class UserQuestionState(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey('question.id'), unique=True, nullable=False)
    user_ans = db.Column(db.String(100), nullable=True)
    is_correct = db.Column(db.Boolean, nullable=True)
    show_solution = db.Column(db.Boolean, default=False)


class Variant(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    tasks = db.relationship('VariantTask', backref='variant', lazy=True, cascade="all, delete-orphan")


class VariantTask(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    variant_id = db.Column(db.Integer, db.ForeignKey('variant.id'), nullable=False)
    num = db.Column(db.Integer, nullable=False)
    topic = db.Column(db.String(255), nullable=False)
    text = db.Column(db.Text, nullable=False)
    answer = db.Column(db.String(100), nullable=False)


class VariantResult(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    variant_id = db.Column(db.Integer, db.ForeignKey('variant.id'), unique=True, nullable=False)
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)
    answers_json = db.Column(db.Text, nullable=False)  # Храним словарь ответов в JSON

from seed_data import INITIAL_QUESTIONS, INITIAL_VARIANTS


def init_db():
    """Заполняет базу стартовыми данными, если она пуста."""
    db.create_all()

    if Question.query.count() == 0:
        for q in INITIAL_QUESTIONS:
            db.session.add(Question(
                id=q["id"],
                task_num=q["task_num"],
                topic=q["topic"],
                text=q["text"],
                image=q.get("image"),
                correct_answer=q["correct_answer"],
                solution=q["solution"]
            ))

    if Variant.query.count() == 0:
        for v_num in range(1, 6):
            new_var = Variant(title=f"Вариант № {v_num} (Решу ЕГЭ)")
            db.session.add(new_var)
            db.session.flush()
            for num in range(1, 28):
                tasks_of_num = Question.query.filter_by(task_num=num).all()
                if tasks_of_num:
                    chosen = tasks_of_num[(v_num - 1) % len(tasks_of_num)]
                    db.session.add(VariantTask(
                        variant_id=new_var.id,
                        num=num,
                        topic=chosen.topic,
                        text=chosen.text,
                        answer=chosen.correct_answer
                    ))


    db.session.commit()


# ================= ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ =================

def get_user_data_dict():
    """Формирует структуру data, совместимую с вашим шаблоном index.html."""
    states = UserQuestionState.query.all()
    answers = {}
    show_solutions = set()

    for st in states:
        if st.user_ans is not None:
            answers[st.question_id] = {
                "user_ans": st.user_ans,
                "is_correct": st.is_correct
            }
        if st.show_solution:
            show_solutions.add(st.question_id)

    return {
        "answers": answers,
        "show_solutions": show_solutions
    }


# ================= МАРШРУТЫ =================

@app.route('/', methods=['GET'])
def index():
    tasks = Question.query.order_by(Question.task_num, Question.id).all()
    return render_template('index.html', tasks=tasks, data=get_user_data_dict())


@app.route('/check/<int:task_id>', methods=['POST'])
def check_answer(task_id):
    user_ans = request.form.get('user_answer', '').strip().replace(" ", "")
    task = Question.query.get(task_id)

    if task:
        is_correct = (user_ans.lower() == task.correct_answer.lower())
        state = UserQuestionState.query.filter_by(question_id=task_id).first()
        if not state:
            state = UserQuestionState(question_id=task_id)
            db.session.add(state)

        state.user_ans = user_ans
        state.is_correct = is_correct
        db.session.commit()

    return redirect(url_for('index'))


@app.route('/solution/<int:task_id>', methods=['POST'])
def toggle_solution(task_id):
    state = UserQuestionState.query.filter_by(question_id=task_id).first()
    if not state:
        state = UserQuestionState(question_id=task_id, show_solution=True)
        db.session.add(state)
    else:
        state.show_solution = not state.show_solution

    db.session.commit()
    return redirect(url_for('index'))


@app.route('/python-guide')
def python_guide():
    return render_template('python_guide.html')


@app.route('/scale')
def score_scale():
    return render_template('score_scale.html')


@app.route('/video-review')
def video_review():
    return render_template('video_review.html')


@app.route('/variants', methods=['GET', 'POST'])
@app.route('/variants/<int:var_id>', methods=['GET', 'POST'])
def variants(var_id=None):
    all_variants_list = Variant.query.order_by(Variant.id).all()
    if not all_variants_list:
        return "Варианты не найдены в базе данных", 404

    variants_dict = {v.id: v for v in all_variants_list}

    if var_id not in variants_dict:
        var_id = all_variants_list[0].id

    current_variant = variants_dict[var_id]
    tasks_sorted = sorted(current_variant.tasks, key=lambda x: x.num)

    if request.method == 'POST':
        user_answers = {}
        score = 0
        for task in tasks_sorted:
            t_num = task.num
            raw_ans = request.form.get(f"ans_{t_num}", "")
            ans = ' '.join(raw_ans.split())
            correct_ans = str(task.answer)
            is_correct = (ans.lower() == correct_ans.lower()) and (correct_ans != "")
            if is_correct:
                score += 1
            user_answers[str(t_num)] = {
                "user_ans": ans,
                "is_correct": is_correct,
                "correct_ans": correct_ans
            }

        res_record = VariantResult.query.filter_by(variant_id=var_id).first()
        if not res_record:
            res_record = VariantResult(variant_id=var_id)
            db.session.add(res_record)

        res_record.score = score
        res_record.total = len(tasks_sorted)
        res_record.answers_json = json.dumps(user_answers, ensure_ascii=False)
        db.session.commit()

    # Формируем результат в формате, понятном шаблону variants.html
    saved_res = VariantResult.query.filter_by(variant_id=var_id).first()
    result_data = None
    if saved_res:
        raw_dict = json.loads(saved_res.answers_json)
        # Преобразуем ключи обратно в int, как было в оригинале
        answers_int_keys = {int(k): v for k, v in raw_dict.items()}
        result_data = {
            "answers": answers_int_keys,
            "score": saved_res.score,
            "total": saved_res.total
        }
    return render_template(
        'variants.html',
        variants=variants_dict,
        current_id=var_id,
        variant=current_variant,
        result=result_data
    )
@app.route('/variants/generate', methods=['POST'])
def generate_variant():
    new_tasks = []
    for num in range(1, 28):
        tasks_of_num = Question.query.filter_by(task_num=num).all()
        if tasks_of_num:
            new_tasks.append(random.choice(tasks_of_num))

    if new_tasks:
        next_num = Variant.query.count() + 1
        new_var = Variant(title=f"Вариант № {next_num} (Случайный)")
        db.session.add(new_var)
        db.session.flush()
        for q in new_tasks:
            db.session.add(VariantTask(
                variant_id=new_var.id,
                num=q.task_num,
                topic=q.topic,
                text=q.text,
                answer=q.correct_answer
            ))
        db.session.commit()
        return redirect(url_for('variants', var_id=new_var.id))
    return redirect(url_for('variants'))

if __name__ == '__main__':
    with app.app_context():
        init_db()
    app.run(host='0.0.0.0', port=5000, debug=False)




