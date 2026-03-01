import os
import sqlite3
import random
import string
from flask import Flask, request, jsonify, render_template_string, session, redirect, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'supersecretkey'

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'mp4', 'webm', 'mov'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# ===== База данных =====
conn = sqlite3.connect('utopia.db', check_same_thread=False)
c = conn.cursor()

c.execute("""CREATE TABLE IF NOT EXISTS users
             (email TEXT UNIQUE,
              nick TEXT UNIQUE,
              password TEXT,
              code TEXT)""")

c.execute("""CREATE TABLE IF NOT EXISTS messages
             (nick TEXT,
              text TEXT,
              is_file INTEGER)""")  # is_file=1 если это фото/видео
conn.commit()

# ===== HTML =====
MAIN_PAGE = """
<!DOCTYPE html>
<html>
<head><title>utopia</title></head>
<body>
<h1>utopia</h1>
{% if 'nick' in session %}
<p>Вы вошли как {{session['nick']}}</p>
<a href='/logout'>Выйти</a><br><br>
<a href='/chat'>Перейти в чат</a>
{% else %}
<a href='/login'>Войти</a><br>
<a href='/register'>Зарегистрироваться</a>
{% endif %}
</body>
</html>
"""

CHAT_PAGE = """
<!DOCTYPE html>
<html>
<head>
<title>utopia</title>
<style>
body { font-family: sans-serif; padding: 20px; }
#messages { border: 1px solid #ccc; padding: 10px; max-width: 700px; height: 400px; overflow-y: scroll; }
.msg { margin-bottom: 15px; }
img, video { margin-top:5px; border-radius:8px; }
</style>
</head>
<body>
<h1>utopia</h1>
<p>Вы вошли как: {{nick}}</p>

<form id="file_form" enctype="multipart/form-data">
    <input type="file" id="file_input" name="file">
    <button type="button" onclick="sendFile()">Отправить файл</button>
</form><br>

<input type="text" id="input_msg" placeholder="Введите сообщение" style="width:400px;">
<button onclick="sendMessage()">Отправить</button>

<div id="messages"></div>

<script>
async function update() {
    let res = await fetch("/messages");
    let data = await res.json();
    let container = document.getElementById("messages");
    container.innerHTML = "";

    data.forEach(msg => {
        let div = document.createElement("div");
        div.className = "msg";

        if(msg.is_file === 1){
            let ext = msg.text.split('.').pop().toLowerCase();
            if(["png","jpg","jpeg","gif"].includes(ext)){
                div.innerHTML = msg.nick + ":<br><img src='"+msg.text+"' width='250'>";
            } else if(["mp4","webm","mov"].includes(ext)){
                div.innerHTML = msg.nick + 
                ":<br><video width='300' controls>" +
                "<source src='"+msg.text+"'>" +
                "Ваш браузер не поддерживает видео." +
                "</video>";
            } else{
                div.innerHTML = msg.nick + ": <a href='"+msg.text+"' target='_blank'>Скачать файл</a>";
            }
        } else {
            div.textContent = msg.nick + ": " + msg.text;
        }

        container.appendChild(div);
    });

    container.scrollTop = container.scrollHeight;
}

async function sendMessage() {
    let msg = document.getElementById("input_msg").value;
    if(!msg) return;
    await fetch("/send", {
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({text:msg})
    });
    document.getElementById("input_msg").value="";
    update();
}

async function sendFile(){
    let form = document.getElementById("file_form");
    let formData = new FormData(form);
    let file = document.getElementById("file_input").files[0];
    if(!file) return;
    formData.append("file", file);
    await fetch("/send_file", {method:"POST", body: formData});
    document.getElementById("file_input").value="";
    update();
}

setInterval(update, 1000);
update();
</script>
</body>
</html>
"""

# ===== Проверка расширений =====
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# ===== Главная =====
@app.route("/")
def index():
    return render_template_string(MAIN_PAGE, session=session)

# ===== Регистрация =====
@app.route("/register", methods=["GET","POST"])
def register_page():
    if request.method=="POST":
        email = request.form.get("email")
        nick = request.form.get("nick")
        password = request.form.get("password")
        hashed = generate_password_hash(password)
        code = ''.join(random.choices(string.ascii_letters + string.digits, k=6))

        c.execute("SELECT password FROM users WHERE email=? OR nick=?", (email, nick))
        result = c.fetchone()
        if result:
            if check_password_hash(result[0], password):
                session['nick'] = nick
                return redirect("/chat")
            else:
                return "Email или Nick уже используются, но пароль не совпадает!"
        c.execute("INSERT INTO users (email, nick, password, code) VALUES (?,?,?,?)",
                  (email, nick, hashed, code))
        conn.commit()
        return f"Регистрация успешна! Ваш код: {code}<br><a href='/login'>Войти</a>"
    return """
    <h2>Регистрация</h2>
    <form method='post'>
        Email: <input name='email'><br>
        Nick: <input name='nick'><br>
        Password: <input name='password' type='password'><br>
        <input type='submit' value='Register'>
    </form>
    """

# ===== Вход =====
@app.route("/login", methods=["GET","POST"])
def login_page():
    if request.method=="POST":
        email = request.form.get("email")
        password = request.form.get("password")
        c.execute("SELECT nick,password FROM users WHERE email=? OR nick=?", (email,email))
        result = c.fetchone()
        if result and check_password_hash(result[1], password):
            session['nick'] = result[0]
            return redirect("/chat")
        return "Неверный логин или пароль"
    return """
    <h2>Login</h2>
    <form method='post'>
        Email или Nick: <input name='email'><br>
        Password: <input name='password' type='password'><br>
        <input type='submit' value='Login'>
    </form>
    """

# ===== Чат =====
@app.route("/chat")
def chat():
    if 'nick' in session:
        return render_template_string(CHAT_PAGE, nick=session['nick'])
    return redirect("/login")

# ===== Отправка текста =====
@app.route("/send", methods=["POST"])
def send():
    if 'nick' not in session:
        return jsonify({"status":"error"})
    data = request.json
    text = data.get("text")
    if text:
        c.execute("INSERT INTO messages (nick, text, is_file) VALUES (?,?,?)",
                  (session['nick'], text, 0))
        conn.commit()
        return jsonify({"status":"ok"})
    return jsonify({"status":"error"})

# ===== Отправка фото/видео =====
@app.route("/send_file", methods=["POST"])
def send_file():
    if 'nick' not in session:
        return jsonify({"status":"error"})
    if 'file' not in request.files:
        return jsonify({"status":"error"})
    file = request.files['file']
    if file.filename=='' or not allowed_file(file.filename):
        return jsonify({"status":"error"})
    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)
    c.execute("INSERT INTO messages (nick, text, is_file) VALUES (?,?,?)",
              (session['nick'], f"/uploads/{filename}", 1))
    conn.commit()
    return jsonify({"status":"ok"})

# ===== Получение сообщений =====
@app.route("/messages")
def get_messages():
    c.execute("SELECT nick,text,is_file FROM messages")
    msgs = [{"nick": nick, "text": text, "is_file": int(is_file)} for nick,text,is_file in c.fetchall()]
    return jsonify(msgs)

# ===== Скачивание файлов =====
@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# ===== Выход =====
@app.route("/logout")
def logout():
    session.pop('nick', None)
    return redirect("/")

# ===== Запуск =====
if __name__=="__main__":
    app.run(host="0.0.0.0", port=5000)