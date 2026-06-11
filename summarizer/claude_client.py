"""
DeepSeek API 客户端：封装了和 DeepSeek 对话的逻辑
================================================
知识点：
  1. class 封装 —— SummaryClient 把 API 调用细节包起来
  2. try-except —— API 调用可能失败，必须处理异常
  3. f-string —— 动态构建提示词
  4. 环境变量 —— API Key 不写死在代码里，用 .env 管理
  5. OpenAI SDK —— DeepSeek 兼容 OpenAI 接口格式
"""
import os
from openai import OpenAI
from dotenv import load_dotenv

# 加载 .env 文件中的环境变量
load_dotenv()


class SummaryClient:
    """
    文章总结器客户端
    =================
    封装了调用 DeepSeek API 的所有逻辑，
    外部只需 client.summarize(text) 就能得到结果。
    """

    def __init__(self):
        # 从环境变量读取 API Key（不写死在代码里！）
        api_key = os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise ValueError("请在 .env 文件中设置 DEEPSEEK_API_KEY")

        # 创建 OpenAI 客户端（指向 DeepSeek 的地址）
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://api.deepseek.com"
        )

    def _call_api(self, system_prompt: str, user_message: str, max_tokens: int = 2048) -> str:
        """
        统一的 API 调用方法（封装重复代码）
        ==================================
        DeepSeek 使用 OpenAI 兼容的 Chat Completions 格式：
          - system 消息：设定 AI 的角色和行为
          - user 消息：用户的具体问题

        参数:
            system_prompt: 系统提示词（角色设定）
            user_message:  用户消息（具体任务）
            max_tokens:    最大输出长度

        返回:
            AI 的回复文本
        """
        response = self.client.chat.completions.create(
            model="deepseek-chat",
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ]
        )
        # 提取回复内容
        return response.choices[0].message.content

    def summarize(self, text: str, length: str = "中",
                  focus: str = "", context: list = None) -> dict:
        """
        调用 DeepSeek API 生成文章摘要（支持定制方向和上下文记忆）

        参数:
            text:    要总结的文章内容
            length:  摘要长度（"短" / "中" / "详"）
            focus:   用户指定的总结方向，如"从商业角度分析"、"重点关注技术原理"
            context: 之前的摘要历史列表 [{"title":"...", "summary":"..."}, ...]
                     AI 会参考这些上下文来建立知识关联

        返回:
            dict = {
                "summary": "摘要内容...",
                "key_points": ["要点1", "要点2", ...],
                "word_count": 原文字数,
                "error": None
            }
        """
        # ---- 1. 根据长度模式构建不同的提示词指令 ----
        length_prompts = {
            "短": "请用2-3句话概括这篇文章的核心内容。",
            "中": "请生成一份简洁的摘要（约150-200字），并列出3-5个关键要点。",
            "详": "请生成一份详细的摘要（约300-400字），包含：\n"
                  "1) 文章主题概述\n2) 核心观点分段总结\n3) 5-8个关键要点\n4) 一句话总结",
        }
        length_instruction = length_prompts.get(length, length_prompts["中"])

        # ---- 2. 构建 system prompt（基础 + 定制方向 + 上下文） ----
        system_prompt = (
            "你是一个专业的文章总结助手。你的任务是阅读用户提供的文章，"
            "并生成高质量的摘要。\n\n"
            "核心要求：\n"
            "- 严格根据文章内容总结，不要添加原文没有的信息\n"
            "- 使用简洁清晰的中文\n"
            "- 按照指定格式输出"
        )

        # 2a. 注入用户定制的总结方向
        if focus:
            system_prompt += (
                f"\n\n【特别关注方向】\n"
                f"用户在本次总结中特别关注：{focus}\n"
                f"请在总结时优先突出与此方向相关的内容，"
                f"从该角度提炼关键信息。"
            )

        # 2b. 注入上下文记忆（之前的文章摘要）
        if context:
            context_text = "\n".join([
                f"- [{c.get('title', '文章')}] {c.get('summary', '')[:200]}"
                for c in context[-5:]  # 最多取最近5条，避免token过长
            ])
            system_prompt += (
                f"\n\n【上下文记忆 — 用户之前读过的文章】\n"
                f"{context_text}\n\n"
                f"请利用以上上下文：\n"
                f"- 如果当前文章与之前文章有关联（相同主题、补充观点、对立观点等），"
                f"请在摘要中指出关联\n"
                f"- 如果有矛盾或不同视角，请点明\n"
                f"- 如果完全不相关，则忽略上下文，正常总结"
            )

        # ---- 3. 调用 DeepSeek API ----
        try:
            summary = self._call_api(
                system_prompt=system_prompt,
                user_message=f"以下是需要总结的文章：\n\n{text}\n\n{length_instruction}",
                max_tokens=2048
            )

            word_count = len(text)

            # ---- 4. 提取关键要点（也传递 focus 和 context） ----
            key_points = self._extract_key_points(text, summary, focus, context)

            return {
                "summary": summary,
                "key_points": key_points,
                "word_count": word_count,
                "error": None
            }

        except Exception as e:
            return {
                "summary": "",
                "key_points": [],
                "word_count": len(text),
                "error": f"API 调用失败: {str(e)}"
            }

    def _extract_key_points(self, text: str, summary: str,
                            focus: str = "", context: list = None) -> list:
        """
        从原文和摘要中提炼出 bullet-point 格式的关键要点
        同样支持 focus 和 context 来定向提炼
        """
        try:
            system_prompt = "你是一个信息提炼专家。请从文章中提取最核心的关键要点。"

            if focus:
                system_prompt += f" 用户特别关注：{focus}，请优先提取与此相关的要点。"

            if context:
                context_brief = "; ".join([
                    c.get('title', '') for c in context[-3:]
                ])
                system_prompt += (
                    f" 用户之前读过：{context_brief}。"
                    "如有跨文章的重要关联，请在要点中体现。"
                )

            response = self._call_api(
                system_prompt=system_prompt,
                user_message=(
                    f"原文摘要：{summary}\n\n"
                    "请提炼出这篇文章的3-5个最关键要点，"
                    "以列表形式输出，每行一个要点，"
                    "格式：- 要点内容"
                ),
                max_tokens=1024
            )

            # 解析回复，提取以 - 开头的行
            points = []
            for line in response.strip().split("\n"):
                line = line.strip()
                if line.startswith("-") or line.startswith("•"):
                    point = line.lstrip("-• ").strip()
                    if point:
                        points.append(point)

            return points if points else ["未能提取关键要点"]

        except Exception:
            return ["关键要点提取失败"]

    def fetch_url_content(self, url: str) -> dict:
        """
        从 URL 抓取文章内容

        参数:
            url: 文章链接

        返回:
            dict = {"title": "...", "content": "...", "error": None}
        """
        try:
            import requests
            from bs4 import BeautifulSoup

            # 发送 HTTP 请求（模拟浏览器，避免被拒绝）
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                )
            }
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()  # 状态码不是 200 就抛异常
            response.encoding = response.apparent_encoding  # 自动检测编码

            # 用 BeautifulSoup 解析 HTML
            soup = BeautifulSoup(response.text, "lxml")

            # 提取标题
            title = ""
            if soup.title:
                title = soup.title.get_text(strip=True)

            # 提取正文（去掉 script / style 标签）
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()

            # 获取所有文字内容
            content = soup.get_text()

            # 清理：合并多余空白
            lines = (line.strip() for line in content.splitlines())
            chunks = (line for line in lines if line)
            content = "\n".join(chunks)

            # 限制文章长度，避免超出 API token 限制
            max_chars = 8000
            if len(content) > max_chars:
                content = content[:max_chars] + "\n...(内容过长，已截断)"

            return {
                "title": title or "未知标题",
                "content": content,
                "error": None
            }

        except requests.exceptions.Timeout:
            return {"title": "", "content": "", "error": "请求超时，请检查链接是否可访问"}
        except requests.exceptions.ConnectionError:
            return {"title": "", "content": "", "error": "无法连接到该网址"}
        except Exception as e:
            return {"title": "", "content": "", "error": f"抓取失败: {str(e)}"}
