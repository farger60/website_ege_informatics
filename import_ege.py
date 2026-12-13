import re
import time
from sdamgia import SdamGIA
from app import app, db, Question

sdamgia = SdamGIA()


def import_all_ege_tasks(tasks_per_number=5):
    """Скачивает по N задач для каждого из 27 заданий ЕГЭ по информатике."""
    with app.app_context():
        db.create_all()

        print("Получаем каталог с Решу ЕГЭ...")
        catalog = sdamgia.get_catalog('inf')

        if not catalog:
            print("Не удалось получить каталог (возможно, Решу ЕГЭ временно заблокировал запрос).")
            return

        for idx, topic_info in enumerate(catalog, start=1):
            topic_name = topic_info.get('topic_name', f'Задание {idx}')

            # Ищем первое число в названии темы (например, "1", "Задание 1", "1.")
            match = re.search(r'\d+', topic_name)
            task_num = int(match.group()) if match else idx

            if task_num > 27:
                continue

            print(f"\n--- Загружаем Задание №{task_num}: {topic_name} ---")

            problem_ids = []
            for sub in topic_info.get('categories', []):
                cat_id = sub.get('category_id')
                if cat_id:
                    ids = sdamgia.get_category_by_id('inf', cat_id)
                    if ids:
                        problem_ids.extend(ids)
                if len(problem_ids) >= tasks_per_number:
                    break

            added = 0
            for pid in dict.fromkeys(problem_ids):
                if added >= tasks_per_number:
                    break

                existing = Question.query.filter(Question.topic.contains(f"#{pid}")).first()
                if existing:
                    continue

                try:
                    data = sdamgia.get_problem_by_id('inf', str(pid))
                    if not data or not data.get('answer'):
                        continue

                    img_url = data['condition']['images'][0] if data['condition'].get('images') else None

                    q = Question(
                        task_num=task_num,
                        topic=f"{topic_name} (#{pid})",
                        text=data['condition']['text'],
                        image=img_url,
                        correct_answer=str(data['answer']).strip(),
                        solution=data['solution']['text']
                    )
                    db.session.add(q)
                    db.session.commit()

                    added += 1
                    print(f"  [+] Добавлена задача #{pid} ({added}/{tasks_per_number})")
                    time.sleep(0.5)

                except Exception as e:
                    print(f"  [!] Ошибка при загрузке #{pid}: {e}")

        print("\nЗагрузка завершена!")


if __name__ == '__main__':
    import_all_ege_tasks(tasks_per_number=5)
