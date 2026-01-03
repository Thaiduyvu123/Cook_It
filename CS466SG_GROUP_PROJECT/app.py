from flask import Flask, render_template, request, redirect, url_for, session
import requests
import mysql.connector
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your_secret_key'

GEMINI_API_KEY = "AIzaSyAlzLu6Pe7EXjSEx1E-UZnjcM5K4O0QD_E"
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"

# Đăng ký
@app.route('/register', methods=['GET', 'POST'])
def register():
    error = None
    if request.method == 'POST':
        fullname = request.form['fullname']
        username = request.form['username']
        password = request.form['password']
        conn = mysql.connector.connect(
            host="127.0.0.1",
            port=3306,
            user="root",
            password="123456",
            database="myweb"
        )
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE user=%s", (username,))
        existing_user = cursor.fetchone()
        if existing_user:
            error = 'Tên đăng nhập đã tồn tại!'
        else:
            cursor.execute(
                "INSERT INTO users (name, user, password) VALUES (%s, %s, %s)",
                (fullname, username, password)
            )
            conn.commit()
            conn.close()
            return redirect(url_for('login'))
        conn.close()
    return render_template('register.html', error=error)

# Đăng nhập
@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = mysql.connector.connect(
            host="127.0.0.1",
            port=3306,
            user="root",
            password="123456",
            database="myweb"
        )
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE user=%s AND password=%s", (username, password))
        user = cursor.fetchone()
        conn.close()
        if user:
            session['logged_in'] = True
            session['username'] = username
            return redirect(url_for('homepage'))
        else:
            error = 'Sai tên đăng nhập hoặc mật khẩu!'
    return render_template('login.html', error=error)

# Trang chủ (homepage)
@app.route('/', methods=['GET', 'POST'])
@app.route('/homepage', methods=['GET', 'POST'])
def homepage():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    suggestion = None
    message = request.args.get('message')  # Lấy message từ query string
    recipe_id = None   # <-- Thêm dòng này để tránh lỗi UnboundLocalError
    if request.method == 'POST':
        ingredients = request.form['ingredients']
        username = session.get('username')

        # Lấy user_id
        conn = mysql.connector.connect(
            host="127.0.0.1",
            port=3306,
            user="root",
            password="123456",
            database="myweb"
        )
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT user_id FROM users WHERE user=%s", (username,))
        user_row = cursor.fetchone()
        user_id = user_row['user_id'] if user_row and 'user_id' in user_row else None
        if user_id is None:
            conn.close()
            return render_template('homepage.html', suggestion="Không tìm thấy người dùng.")

        # Gọi API Gemini
        prompt = f"Tôi có các nguyên liệu sau: {ingredients}. Gợi ý món ăn tôi có thể làm và hướng dẫn chi tiết cách làm."
        headers = {'Content-Type': 'application/json'}
        data = {
            "contents": [
                {
                    "parts": [
                        {
                            "text": prompt
                        }
                    ]
                }
            ]
        }
        response = requests.post(GEMINI_API_URL, headers=headers, json=data)
        if response.ok:
            result = response.json()
            suggestion = result.get('candidates', [{}])[0].get('content', {}).get('parts', [{}])[0].get('text', '')
        else:
            suggestion = "Đã có lỗi xảy ra khi gọi API."

        # Lưu vào recipes (lấy tên món là dòng đầu tiên)
        recipe_id = None
        if suggestion:
            lines = suggestion.split('\n')
            recipe_name = lines[0][:255] if lines else "Món ăn AI"
            recipe_instructions = suggestion
            # Kiểm tra đã có món này chưa (theo tên và nguyên liệu)
            cursor.execute(
                "SELECT recipe_id FROM recipes WHERE name = %s AND ingredients = %s",
                (recipe_name, ingredients)
            )
            recipe_row = cursor.fetchone()
            if recipe_row and 'recipe_id' in recipe_row and recipe_row['recipe_id'] is not None:
                try:
                    recipe_id = int(recipe_row['recipe_id'])
                except Exception:
                    recipe_id = None
            else:
                cursor.execute(
                    "INSERT INTO recipes (name, ingredients, instructions) VALUES (%s, %s, %s)",
                    (recipe_name, ingredients, recipe_instructions)
                )
                recipe_id = cursor.lastrowid
                conn.commit()

        # Lưu vào search_history (có recipe_id)
        if user_id is not None:
            rid = int(recipe_id) if recipe_id is not None else None
            cursor.execute(
                "INSERT INTO search_history (user_id, searched_ingredients, search_time, recipe_id) VALUES (%s, %s, %s, %s)",
                (int(user_id), ingredients, datetime.now(), rid)
            )
            conn.commit()
        conn.close()

    # Truyền recipe_id vào template
    return render_template('homepage.html', suggestion=suggestion, message=message, recipe_id=recipe_id)

# Thêm món ăn vào yêu thích
@app.route('/add_favorite', methods=['POST'])
def add_favorite():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    username = session.get('username')
    recipe_id = request.form.get('recipe_id')
    try:
        recipe_id = int(recipe_id)
    except (TypeError, ValueError):
        return redirect(url_for('homepage', message="ID món ăn không hợp lệ!"))

    conn = mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user="root",
        password="123456",
        database="myweb"
    )
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT user_id FROM users WHERE user = %s", (username,))
    user_row = cursor.fetchone()
    user_id = user_row['user_id'] if user_row and 'user_id' in user_row else None
    if user_id is None:
        conn.close()
        return redirect(url_for('homepage', message="Không tìm thấy người dùng."))

    # Kiểm tra đã có trong favorites chưa
    cursor.execute("SELECT * FROM favorites WHERE user_id = %s AND recipe_id = %s", (user_id, recipe_id))
    if cursor.fetchone():
        conn.close()
        return redirect(url_for('homepage', message="Món ăn đã có trong danh sách yêu thích!"))
    else:
        try:
            cursor.execute("INSERT INTO favorites (user_id, recipe_id) VALUES (%s, %s)", (user_id, recipe_id))
            conn.commit()
            conn.close()
            return redirect(url_for('homepage', message="Đã thêm vào danh sách yêu thích!"))
        except Exception as e:
            conn.rollback()
            conn.close()
            return redirect(url_for('homepage', message=f"Lỗi khi thêm vào danh sách yêu thích: {e}"))

# Hiển thị danh sách món ăn yêu thích
@app.route('/favorite', methods=['GET', 'POST'])
def favorite():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    username = session.get('username')
    conn = mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user="root",
        password="123456",
        database="myweb"
    )
    cursor = conn.cursor(dictionary=True)
    # Lấy user_id
    cursor.execute("SELECT user_id FROM users WHERE user=%s", (username,))
    user_row = cursor.fetchone()
    user_id = user_row['user_id'] if user_row and 'user_id' in user_row else None
    if user_id is None:
        conn.close()
        return render_template('favorite.html', favorites=[])

    # Lấy danh sách món ăn yêu thích (join với recipes)
    cursor.execute("""
        SELECT r.name, r.instructions
        FROM recipes r
        JOIN favorites f ON f.recipe_id = r.recipe_id
        WHERE f.user_id = %s
    """, (int(user_id),))
    favorite_recipes = cursor.fetchall()
    conn.close()
    return render_template('favorite.html', favorites=favorite_recipes)

# Hiển thị lịch sử tìm kiếm
@app.route('/history')
def history():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    username = session.get('username')
    conn = mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user="root",
        password="123456",
        database="myweb"
    )
    cursor = conn.cursor(dictionary=True)
    # Lấy user_id
    cursor.execute("SELECT user_id FROM users WHERE user=%s", (username,))
    user_row = cursor.fetchone()
    user_id = user_row['user_id'] if user_row and 'user_id' in user_row else None
    if user_id is None:
        conn.close()
        return render_template('history.html', history=[])

    # Truy vấn lịch sử + hướng dẫn
    cursor.execute("""
        SELECT sh.id, sh.searched_ingredients, sh.search_time, r.instructions
        FROM search_history sh
        LEFT JOIN recipes r ON sh.recipe_id = r.recipe_id
        WHERE sh.user_id = %s
        ORDER BY sh.search_time DESC
    """, (int(user_id),))
    history_data = cursor.fetchall()
    conn.close()
    return render_template('history.html', history=history_data)

# Đăng xuất
@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    session.pop('username', None)
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)
