# -*- coding: utf-8 -*-
"""
Тренажёр общения со сложными клиентами
Flask-приложение для отработки навыков коммуникации
"""

import os
import random
import sqlite3
import json
from datetime import datetime
from flask import Flask, render_template, request, jsonify, g, send_from_directory
from dotenv import load_dotenv

# Загрузка переменных окружения из .env файла
load_dotenv()

app = Flask(__name__, static_folder='static')

# ============================================================================
# КОНФИГУРАЦИЯ
# ============================================================================

# Проверка наличия API ключа
USE_API = bool(os.getenv("PROXY_API_KEY"))

# VK API конфигурация
VK_APP_ID = os.getenv("VK_APP_ID", "")
VK_REDIRECT_URI = os.getenv("VK_REDIRECT_URI", "http://127.0.0.1:5000/vk-callback")

# ============================================================================
# БАЗА ДАННЫХ SQLite
# ============================================================================

DATABASE = 'cases.db'

def get_db():
    """Получение подключения к базе данных"""
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    """Закрытие подключения к БД при завершении запроса"""
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    """Инициализация таблицы кейсов"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_type TEXT NOT NULL,
            category TEXT NOT NULL,
            client_name TEXT NOT NULL,
            client_message TEXT NOT NULL,
            user_answer TEXT NOT NULL,
            score INTEGER NOT NULL,
            improved_answer TEXT NOT NULL,
            tags TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            exam_mode BOOLEAN DEFAULT 0,
            exam_scores TEXT
        )
    ''')
    conn.commit()
    conn.close()

# Инициализация БД при запуске
init_db()

# ============================================================================
# ШАБЛОННЫЕ ДАННЫЕ (используются когда нет API)
# ============================================================================

CLIENT_TEMPLATES = {
    "Агрессивный": {
        "Сроки": "Что за херня?! Я сказал сделать это за два дня, а вы уже неделю ничего не делаете! Когда уже будет готово?!",
        "Стоимость": "Вы что, совсем охренели?! Я столько плачу, а вы мне эту фигню подсовываете? Переделывайте и бесплатно!",
        "Технические вопросы": "Почему ничего не работает?! Я заплатил деньги, а оно не работает! Вы что, безрукие?!",
        "Возврат/Гарантия": "Возвращайте мои деньги! Это полное дерьмо! Никогда больше не буду с вами работать!",
        "Другое": "Да что ж такое-то! Я уже устал от вашего безобразия! Когда уже нормально будет?!"
    },
    "Пассивно-агрессивный": {
        "Сроки": "Ну да, конечно... Два дня, говорите... Я просто подумал, может уже пора начинать волноваться? Или вам напомнить?",
        "Стоимость": "Очень интересно... 50 тысяч за сайт... Это, наверное, такой эксклюзивный дизайн, да? Ну ладно, я не буду спрашивать...",
        "Технические вопросы": "Ах, это так задумано... Ну да, конечно, это явно нормально, что ничего не грузится. Просто я не тот пользователь, видимо.",
        "Возврат/Гарантия": "Я, конечно, понимаю, что гарантия это просто слово... Но может хотя бы посмотрите? Ну ладно, как хотите...",
        "Другое": "Мне кажется, или вы совсем забыли про моё задание? Нет, нет, я ничего не имею в виду. Просто интересуюсь..."
    },
    "Требующий скидку": {
        "Сроки": "Сделаете за два дня — заплачу. Нет? Ну тогда я найду того, кто сделает. Вы же хотите получить клиента?",
        "Стоимость": "Я вам столько работы даю, а вы мне такие цены? Давайте по-честному — 30% скидка, и я остаюсь вашим клиентом.",
        "Технические вопросы": "Вот это баг, это баг... Мне кажется, вы должны были всё это предусмотреть. Скидку сделаете?",
        "Возврат/Гарантия": "Я столько заплатил, а вы не можете нормально сделать. Ладно, хоть скидку на следующий заказ дайте.",
        "Другое": "Я же постоянный клиент! Мне положена скидка! Почему вы мне как новому считаете?"
    },
    "Нетерпеливый": {
        "Сроки": "Сколько можно ждать?! Нужно было ещё вчера! Давайте быстрее, у меня времени нет!",
        "Стоимость": "Мне нужно сейчас! Сколько там будет стоить — неважно! Главное — быстро!",
        "Технические вопросы": "Что там с решением?! Я жду уже час! Мне нужно чтобы работало — и сейчас!",
        "Возврат/Гарантия": "Мне нужно решение прямо сейчас! Не хочу ждать пока вы там разберётесь!",
        "Другое": "Быстрее! Мне нужно ещё вчера! Хватит вопросов — просто сделайте!"
    },
    "Я всё знаю лучше": {
        "Сроки": "Я 20 лет в бизнесе, поверьте — сроки должны быть неделя, а не месяц. Вы просто не умеете работать.",
        "Стоимость": "Я знаю рынок — это должно стоить втрое дешевле. Вы меня пытаетесь обмануть? Я же вижу!",
        "Технические вопросы": "Вот этого не надо, я сам знаю что нужно. Сделайте как я говорю, а не как вы хотите!",
        "Возврат/Гарантия": "Вы что, специалист?! Я сам программист, я знаю что вы сделали неправильно. Исправляйте как я скажу!",
        "Другое": "Я уже всё изучил, я знаю как правильно. Вы просто делайте что я говорю и всё."
    },
    "Запутанный": {
        "Сроки": "Слушайте, я понимаю... нет, подождите... вы же делаете... а как это... в общем, когда будет?",
        "Стоимость": "Вот эта штука... которая стоит... как её... короче, сколько надо? А скидка если... нет, подождите...",
        "Технические вопросы": "А вы не могли бы сделать так, чтобы оно как-то... ну, работало? Только не спрашивайте как, я сам не знаю...",
        "Возврат/Гарантия": "Вот та проблема, ну которая... вы её помните? Так вот, она не решена, хотя... впрочем, ладно, разберёмся...",
        "Другое": "Извините, я забыл что хотел сказать... А, точно! Но это не точно... В общем, помогите!"
    }
}

# ============================================================================
# ФУНКЦИИ ГЕНЕРАЦИИ И ОЦЕНКИ
# ============================================================================

def generate_client_template(client_type, category, client_name):
    """Генерирует текст клиента на основе шаблона."""
    template = CLIENT_TEMPLATES.get(client_type, {}).get(category, "Здравствуйте! У меня есть вопрос к вам.")
    return f"{client_name}: {template}"


def generate_client_api(client_type, category, client_name):
    """TODO: Реализовать вызов proxy API для генерации клиента."""
    return generate_client_template(client_type, category, client_name)


def evaluate_response_template(user_response, client_name, client_type, tone):
    """Оценивает ответ пользователя на основе шаблонов."""
    score = 5
    recommendations = []

    # Проверка: обращение по имени
    if client_name.lower() in user_response.lower():
        score += 1
    else:
        recommendations.append(f"Обращайтесь к клиенту по имени ({client_name})")

    # Проверка: вежливость
    polite_words = ["здравствуйте", "спасибо", "пожалуйста", "благодарю", "добрый"]
    if any(word in user_response.lower() for word in polite_words):
        score += 1
    else:
        recommendations.append("Добавьте вежливые обращения и благодарности")

    # Проверка: отсутствие агрессии
    aggressive_words = ["дурак", "идиот", "тупой", "безрукий", "херня", "дерьмо"]
    if any(word in user_response.lower() for word in aggressive_words):
        score -= 2
        recommendations.append("Избегайте агрессивных выражений")
    else:
        score += 1

    # Проверка: конкретика
    if len(user_response.split()) > 10:
        score += 1
    else:
        recommendations.append("Расширьте ответ, добавьте конкретику")

    # Проверка: соответствие тону
    tone_scores = {
        "official": ["уважаемый", "господин", "госпожа", "с уважением", "корректно"],
        "friendly": ["привет", "друзья", "классно", "супер", "рады"],
        "brief": ["ок", "понял", "сделаю", "готово"],
        "empathetic": ["понимаю", "сочувствую", "действительно", "непросто"]
    }

    if tone in tone_scores:
        if any(word in user_response.lower() for word in tone_scores[tone]):
            score += 1
        else:
            recommendations.append(f"Используйте слова, соответствующие тону '{tone}'")

    # Ограничение оценки 1-10
    score = max(1, min(10, score))

    # Генерация улучшенного ответа
    improved = f"Здравствуйте, {client_name}!\n\n"

    if tone == "official":
        improved += "Благодарю за обращение. Я внимательно изучил вашу ситуацию и готов помочь.\n\n"
        improved += "В ближайшее время предоставлю вам детальную информацию.\n\nС уважением,"
    elif tone == "friendly":
        improved += "Спасибо, что написали! Отлично понимаю вашу ситуацию.\n\n"
        improved += "Скоро всё исправим, не переживайте!\n\nС уважением,"
    elif tone == "brief":
        improved += f"{client_name}, понял. Скоро исправлю.\n\nС уважением,"
    else:
        improved += f"{client_name}, понимаю ваши опасения. Это действительно важный вопрос.\n\n"
        improved += "Давайте разберёмся вместе. Скоро свяжусь с вами.\n\nС уважением,"

    return score, recommendations, improved


def evaluate_response_api(user_response, client_name, client_type, tone):
    """TODO: Реализовать вызов proxy API для оценки ответа."""
    return evaluate_response_template(user_response, client_name, client_type, tone)


# ============================================================================
# РЕЖИМ ЭКЗАМЕНА - РАСШИРЕННАЯ ОЦЕНКА
# ============================================================================

def evaluate_exam_mode(user_response, client_name, tone):
    """
    Расширенная оценка для режима экзамена.
    Оценивает: тон, эмпатия, структура, профессионализм (каждый 0-10)
    """
    scores = {
        "tone": 5,
        "empathy": 5,
        "structure": 5,
        "professionalism": 5
    }
    recommendations = []

    # Оценка тона
    if tone == "official":
        if any(w in user_response.lower() for w in ["уважаемый", "господин", "госпожа", "с уважением"]):
            scores["tone"] = 8
        else:
            scores["tone"] = 5
            recommendations.append("Используйте официальные обращения")
    elif tone == "friendly":
        if any(w in user_response.lower() for w in ["привет", "добрый", "рады"]):
            scores["tone"] = 8
        else:
            scores["tone"] = 5
    elif tone == "empathetic":
        if any(w in user_response.lower() for w in ["понимаю", "сочувствую", "непросто"]):
            scores["tone"] = 8
        else:
            scores["tone"] = 5

    # Оценка эмпатии
    empathy_words = ["понимаю", "сочувствую", "вижу", "знаю", "непросто", "важно"]
    if any(w in user_response.lower() for w in empathy_words):
        scores["empathy"] = 8
        if client_name.lower() not in user_response.lower():
            scores["empathy"] -= 1
            recommendations.append("Обратитесь к клиенту по имени для большей эмпатии")
    else:
        scores["empathy"] = 4
        recommendations.append("Добавьте выражения эмпатии")

    # Оценка структуры
    has_greeting = any(w in user_response.lower() for w in ["здравствуйте", "привет", "добрый"])
    has_body = len(user_response.split()) > 15
    has_closing = any(w in user_response.lower() for w in ["с уважением", "спасибо", "хорошего"])

    if has_greeting and has_body and has_closing:
        scores["structure"] = 9
    elif has_greeting and has_body:
        scores["structure"] = 6
    else:
        scores["structure"] = 4
        recommendations.append("Используйте структуру: приветствие → основная часть → завершение")

    # Оценка профессионализма
    bad_words = ["дурак", "идиот", "тупой", "безрукий", "неумеха"]
    if any(w in user_response.lower() for w in bad_words):
        scores["professionalism"] = 2
        recommendations.append("Избегайте негативных выражений")
    elif len(user_response.split()) > 20:
        scores["professionalism"] = 8
    else:
        scores["professionalism"] = 5
        recommendations.append("Расширьте ответ для большей профессиональности")

    # Итоговая оценка
    total_score = sum(scores.values()) / 4
    total_score = max(1, min(10, round(total_score)))

    return total_score, scores, recommendations


# ============================================================================
# РЕЖИМ НАСТАВНИКА - ПОДСКАЗКИ
# ============================================================================

def get_hint(user_response, client_name):
    """
    Возвращает короткую подсказку (1-2 предложения) без спойлеров.
    """
    if not user_response or len(user_response.strip()) < 5:
        return "Начните писать ответ клиенту..."

    # Проверяем наличие обращения по имени
    if client_name.lower() not in user_response.lower():
        return "Попробуйте обратиться к клиенту по имени в начале ответа."

    # Проверяем наличие приветствия
    greetings = ["здравствуйте", "привет", "добрый день", "доброе утро"]
    if not any(g in user_response.lower() for g in greetings):
        return "Добавьте приветствие в начале ответа."

    # Проверяем длину ответа
    if len(user_response.split()) < 10:
        return "Ваш ответ слишком короткий. Расширьте его, добавив больше деталей."

    # Проверяем наличие эмпатии
    empathy_words = ["понимаю", "сочувствую", "вижу", "знаю"]
    if not any(w in user_response.lower() for w in empathy_words):
        return "Попробуйте показать понимание ситуации клиента."

    # Проверяем наличие конкретики
    if "?" not in user_response and "!" not in user_response:
        return "Добавьте конкретные действия или предложения в ответ."

    return "Хорошее начало! Продолжайте в том же духе."


# ============================================================================
# МАРШРУТЫ
# ============================================================================

@app.route('/')
def index():
    """Главная страница"""
    return render_template('index.html', use_api=USE_API, vk_app_id=VK_APP_ID)


@app.route('/test')
def test_page():
    """Тестовая страница"""
    return render_template('index_test.html')


@app.route('/min')
def minimal():
    """Минимальная страница"""
    return send_from_directory(app.static_folder, 'minimal.html')


# ---------------------------------------------------------------------------
# Существующие маршруты (без изменений)
# ---------------------------------------------------------------------------

@app.route('/generate', methods=['POST'])
def generate_client():
    """Генерирует текст сложного клиента"""
    data = request.get_json()

    client_type = data.get('client_type')
    category = data.get('category')
    client_name = data.get('client_name', 'Клиент')
    use_ai = data.get('use_ai', False)

    if not client_type or not category:
        return jsonify({'error': 'Выберите тип и категорию клиента'}), 400

    if not client_name:
        return jsonify({'error': 'Укажите имя клиента'}), 400

    if USE_API and use_ai:
        client_message = generate_client_api(client_type, category, client_name)
    else:
        client_message = generate_client_template(client_type, category, client_name)

    return jsonify({
        'client_message': client_message,
        'client_name': client_name,
        'client_type': client_type,
        'category': category
    })


@app.route('/evaluate', methods=['POST'])
def evaluate_response():
    """Оценивает ответ пользователя"""
    data = request.get_json()

    user_response = data.get('user_response', '').strip()
    client_name = data.get('client_name', 'Клиент')
    client_type = data.get('client_type', '')
    tone = data.get('tone', 'official')
    use_ai = data.get('use_ai', False)
    exam_mode = data.get('exam_mode', False)

    if not user_response:
        return jsonify({'error': 'Введите ваш ответ'}), 400

    if not client_name:
        return jsonify({'error': 'Сначала сгенерируйте клиента'}), 400

    if exam_mode:
        # Режим экзамена - расширенная оценка
        total_score, scores, recommendations = evaluate_exam_mode(user_response, client_name, tone)
        return jsonify({
            'score': total_score,
            'detailed_scores': scores,
            'recommendations': recommendations,
            'improved_response': evaluate_response_template(user_response, client_name, client_type, tone)[2]
        })
    else:
        # Обычный режим
        if USE_API and use_ai:
            score, recommendations, improved = evaluate_response_api(
                user_response, client_name, client_type, tone
            )
        else:
            score, recommendations, improved = evaluate_response_template(
                user_response, client_name, client_type, tone
            )

        return jsonify({
            'score': score,
            'recommendations': recommendations,
            'improved_response': improved
        })


# ---------------------------------------------------------------------------
# РЕЖИМ ЭКЗАМЕНА
# ---------------------------------------------------------------------------

@app.route('/exam/generate', methods=['POST'])
def exam_generate():
    """
    Генерирует случайного клиента для режима экзамена.
    Без подсказок о типе клиента.
    """
    client_types = list(CLIENT_TEMPLATES.keys())
    categories = ["Сроки", "Стоимость", "Технические вопросы", "Возврат/Гарантия", "Другое"]

    random_type = random.choice(client_types)
    random_category = random.choice(categories)

    # Имя генерируется случайно
    names = ["Алексей", "Мария", "Иван", "Елена", "Дмитрий", "Анна"]
    client_name = random.choice(names)

    # Генерация сообщения
    if USE_API:
        client_message = generate_client_api(random_type, random_category, client_name)
    else:
        client_message = generate_client_template(random_type, random_category, client_name)

    # Возвращаем данные БЕЗ типа клиента (это подсказка!)
    return jsonify({
        'client_message': client_message,
        'client_name': client_name,
        'category': random_category,
        'secret_type': random_type  # Скрыто от пользователя
    })


# ---------------------------------------------------------------------------
# РЕЖИМ НАСТАВНИКА - API ПОДСКАЗОК
# ---------------------------------------------------------------------------

@app.route('/api/hint', methods=['POST'])
def api_hint():
    """
    Возвращает подсказку на основе текущего текста ответа.
    """
    data = request.get_json()
    user_response = data.get('user_response', '')
    client_name = data.get('client_name', 'Клиент')

    hint = get_hint(user_response, client_name)
    return jsonify({'hint': hint})


# ---------------------------------------------------------------------------
# РАБОТА С КЕЙСАМИ (SQLite)
# ---------------------------------------------------------------------------

@app.route('/api/cases/save', methods=['POST'])
def save_case():
    """
    Сохраняет кейс в базу данных.
    """
    data = request.get_json()

    client_type = data.get('client_type')
    category = data.get('category')
    client_name = data.get('client_name')
    client_message = data.get('client_message')
    user_answer = data.get('user_answer')
    score = data.get('score')
    improved_answer = data.get('improved_answer')
    exam_mode = data.get('exam_mode', False)
    exam_scores = data.get('exam_scores')

    # Генерация тегов
    tags = f"#{client_type.lower().replace(' ', '_')} #{category.lower().replace('/', '_')}"

    db = get_db()
    cursor = db.cursor()

    cursor.execute('''
        INSERT INTO cases (client_type, category, client_name, client_message,
                          user_answer, score, improved_answer, tags, exam_mode, exam_scores)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (client_type, category, client_name, client_message, user_answer,
          score, improved_answer, tags, exam_mode, json.dumps(exam_scores) if exam_scores else None))

    db.commit()

    return jsonify({'success': True, 'case_id': cursor.lastrowid})


@app.route('/api/cases', methods=['GET'])
def get_cases():
    """
    Получает все кейсы с возможностью фильтрации по тегу.
    """
    tag = request.args.get('tag')

    db = get_db()
    cursor = db.cursor()

    if tag:
        cursor.execute('''
            SELECT * FROM cases WHERE tags LIKE ? ORDER BY created_at DESC
        ''', (f'%{tag}%',))
    else:
        cursor.execute('SELECT * FROM cases ORDER BY created_at DESC')

    rows = cursor.fetchall()
    cases = []
    for row in rows:
        cases.append({
            'id': row['id'],
            'client_type': row['client_type'],
            'category': row['category'],
            'client_name': row['client_name'],
            'client_message': row['client_message'],
            'user_answer': row['user_answer'],
            'score': row['score'],
            'improved_answer': row['improved_answer'],
            'tags': row['tags'],
            'created_at': row['created_at'],
            'exam_mode': bool(row['exam_mode'])
        })

    return jsonify(cases)


@app.route('/api/cases/<int:case_id>', methods=['GET'])
def get_case(case_id):
    """Получает конкретный кейс по ID"""
    db = get_db()
    cursor = db.cursor()
    cursor.execute('SELECT * FROM cases WHERE id = ?', (case_id,))
    row = cursor.fetchone()

    if not row:
        return jsonify({'error': 'Кейс не найден'}), 404

    return jsonify({
        'id': row['id'],
        'client_type': row['client_type'],
        'category': row['category'],
        'client_name': row['client_name'],
        'client_message': row['client_message'],
        'user_answer': row['user_answer'],
        'score': row['score'],
        'improved_answer': row['improved_answer'],
        'tags': row['tags'],
        'created_at': row['created_at'],
        'exam_mode': bool(row['exam_mode'])
    })


@app.route('/api/cases/search', methods=['GET'])
def search_cases():
    """
    Поиск кейсов по тексту.
    """
    query = request.args.get('q', '')

    if not query:
        return jsonify([])

    db = get_db()
    cursor = db.cursor()
    search_pattern = f'%{query}%'

    cursor.execute('''
        SELECT * FROM cases
        WHERE client_message LIKE ? OR user_answer LIKE ? OR improved_answer LIKE ?
        ORDER BY created_at DESC
    ''', (search_pattern, search_pattern, search_pattern))

    rows = cursor.fetchall()
    cases = []
    for row in rows:
        cases.append({
            'id': row['id'],
            'client_type': row['client_type'],
            'category': row['category'],
            'client_name': row['client_name'],
            'client_message': row['client_message'],
            'user_answer': row['user_answer'],
            'score': row['score'],
            'improved_answer': row['improved_answer'],
            'tags': row['tags'],
            'created_at': row['created_at']
        })

    return jsonify(cases)


# ---------------------------------------------------------------------------
# VK API MARKPOTOЫ
# ---------------------------------------------------------------------------

@app.route('/vk-callback', methods=['GET'])
def vk_callback():
    """
    OAuth callback для ВКонтакте.
    """
    code = request.args.get('code')
    if not code:
        return jsonify({'error': 'Код авторизации не получен'}), 400

    # TODO: Обменять code на access_token
    # https://oauth.vk.com/access_token?client_id=APP_ID&client_secret=APP_SECRET&code=CODE&redirect_uri=REDIRECT_URI

    return render_template('index.html', use_api=USE_API, vk_app_id=VK_APP_ID)


# ============================================================================
# ЗАПУСК ПРИЛОЖЕНИЯ
# ============================================================================

if __name__ == '__main__':
    print(f"Запуск приложения...")
    print(f"Режим API: {'ВКЛ' if USE_API else 'ВЫКЛ'}")
    print(f"VK App ID: {'настроен' if VK_APP_ID else 'не настроен'}")
    print(f"Адрес: http://127.0.0.1:5000")
    app.run(debug=True)