"""
AI 文章总结器 - Flask 主应用（含上下文记忆 + 定制方向）
=====================================================
知识点：
  1. Flask 路由 —— @app.route 把 URL 映射到函数
  2. 请求处理 —— request.form 获取表单数据
  3. 模板渲染 —— render_template 生成 HTML 页面
  4. JSON 接口 —— jsonify 返回 JSON 数据
  5. 上下文记忆 —— 用内存字典存储多篇文章摘要历史
  6. 定制总结 —— 支持用户指定总结方向/角度
"""
from flask import Flask, render_template, request, jsonify, session
from summarizer.claude_client import SummaryClient
from summarizer.file_parser import parse_file, allowed_file, MAX_FILE_SIZE
import uuid
import os

app = Flask(__name__)
app.secret_key = "summarizer-secret-key-2026"  # session 加密需要

# ============================================================
# 全局状态
# ============================================================
# API 客户端
try:
    client = SummaryClient()
    api_ready = True
except ValueError as e:
    client = None
    api_ready = False
    api_error = str(e)

# 上下文记忆存储（内存字典）
# 结构: { session_id: [ {title, summary, key_points, word_count, timestamp}, ... ] }
memory_store = {}


def get_session_id():
    """获取或创建当前用户的 session ID"""
    if "session_id" not in session:
        session["session_id"] = str(uuid.uuid4())[:8]
    return session["session_id"]


def get_memory():
    """获取当前 session 的记忆列表"""
    sid = get_session_id()
    if sid not in memory_store:
        memory_store[sid] = []
    return memory_store[sid]


# ============================================================
# 路由 1：首页
# ============================================================
@app.route("/")
def index():
    return render_template("index.html", api_ready=api_ready)


# ============================================================
# 路由 2：文本总结（支持定制方向 + 上下文记忆）
# ============================================================
@app.route("/summarize", methods=["POST"])
def summarize():
    """
    接收参数:
        content:  文章文本
        url:      文章链接（可选）
        length:   摘要长度（短/中/详）
        focus:    定制总结方向，如"从商业角度分析"（新增）
    """
    if not api_ready:
        return jsonify({"success": False, "error": api_error})

    # ---- 获取输入 ----
    content = request.form.get("content", "").strip()
    url = request.form.get("url", "").strip()
    length = request.form.get("length", "中")
    focus = request.form.get("focus", "").strip()  # 新增：定制方向

    # ---- 处理 URL 抓取 ----
    if url:
        result = client.fetch_url_content(url)
        if result["error"]:
            return jsonify({"success": False, "error": f"链接抓取失败: {result['error']}"})
        content = result["content"]
        title = result["title"]
    elif content:
        title = "用户输入文本"
    else:
        return jsonify({"success": False, "error": "请输入文章内容或文章链接"})

    # ---- 长度检查 ----
    if len(content) < 50:
        return jsonify({"success": False, "error": "文章太短（少于50字）"})

    # ---- 获取上下文记忆 ----
    memory = get_memory()
    context = [
        {"title": m["title"], "summary": m["summary"]}
        for m in memory[-5:]  # 最近5条
    ] if memory else None

    # ---- 调用 API（传入 focus 和 context） ----
    result = client.summarize(
        text=content,
        length=length,
        focus=focus,      # 新增：定制方向
        context=context   # 新增：上下文记忆
    )

    if result["error"]:
        return jsonify({"success": False, "error": result["error"]})

    # ---- 存入记忆 ----
    from datetime import datetime
    memory.append({
        "title": title,
        "summary": result["summary"],
        "key_points": result["key_points"],
        "word_count": result["word_count"],
        "timestamp": datetime.now().strftime("%H:%M:%S")
    })
    # 限制记忆数量，防止内存无限增长
    if len(memory) > 50:
        memory_store[get_session_id()] = memory[-30:]

    # ---- 返回结果 + 记忆状态 ----
    return jsonify({
        "success": True,
        "title": title,
        "summary": result["summary"],
        "key_points": result["key_points"],
        "word_count": result["word_count"],
        "length": length,
        "focus": focus,
        "memory_count": len(memory)  # 当前记忆条数
    })


# ============================================================
# 路由 3：获取上下文记忆列表
# ============================================================
@app.route("/memory")
def get_memory_list():
    """返回当前 session 的所有记忆"""
    memory = get_memory()
    return jsonify({
        "memory": memory,
        "count": len(memory)
    })


# ============================================================
# 路由 4：文件上传 —— 解析文档提取文字
# ============================================================
@app.route("/upload", methods=["POST"])
def upload_file():
    """
    接收上传的文件，提取文本内容

    支持格式: .txt / .docx / .pdf / .pptx
    最大大小: 10MB

    返回:
        JSON = {
            "success": True/False,
            "text": "提取的文字...",
            "filename": "xxx.pdf",
            "word_count": 1234,
            "error": "..."
        }
    """
    # ---- 1. 检查是否有文件 ----
    if "file" not in request.files:
        return jsonify({"success": False, "error": "未选择文件"})

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"success": False, "error": "文件名为空"})

    # ---- 2. 检查格式 ----
    if not allowed_file(file.filename):
        return jsonify({
            "success": False,
            "error": f"不支持的格式。支持: .txt / .docx / .pdf / .pptx"
        })

    # ---- 3. 检查大小 ----
    file.seek(0, os.SEEK_END)
    size = file.tell()
    file.seek(0)
    if size > MAX_FILE_SIZE:
        return jsonify({
            "success": False,
            "error": f"文件过大（{size/1024/1024:.1f}MB），限制 {MAX_FILE_SIZE/1024/1024:.0f}MB"
        })

    # ---- 4. 保存临时文件并解析 ----
    import tempfile
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix="." + file.filename.rsplit(".", 1)[-1])
    try:
        file.save(tmp.name)
        tmp.close()

        result = parse_file(tmp.name, file.filename)

        if result["error"]:
            return jsonify({"success": False, "error": result["error"]})

        return jsonify({
            "success": True,
            "text": result["text"],
            "filename": result["filename"],
            "word_count": len(result["text"])
        })

    finally:
        # 清理临时文件
        try:
            os.unlink(tmp.name)
        except Exception:
            pass


# ============================================================
# 路由 5：清除上下文记忆
# ============================================================
@app.route("/memory/clear", methods=["POST"])
def clear_memory():
    """清空当前 session 的记忆"""
    sid = get_session_id()
    memory_store[sid] = []
    return jsonify({"success": True, "message": "记忆已清除"})


# ============================================================
# 程序入口
# ============================================================
if __name__ == "__main__":
    import sys
    import io
    import os
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

    if api_ready:
        print("DeepSeek API ready (with memory + focus + file upload support)")
    else:
        print(f"WARNING: {api_error}")

    # 生产环境用 gunicorn 启动，这里是本地开发用的
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_ENV", "development") == "development"
    print(f"Starting server: http://0.0.0.0:{port}  (debug={debug})")
    app.run(debug=debug, host="0.0.0.0", port=port)
