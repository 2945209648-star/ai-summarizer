/**
 * AI 文章总结器 - 前端交互逻辑
 * ================================
 * v3: 新增文件上传（拖拽 + 点击）
 */

document.addEventListener("DOMContentLoaded", () => {
    // ---- DOM 元素 ----
    const urlInput         = document.getElementById("urlInput");
    const contentInput     = document.getElementById("contentInput");
    const focusInput       = document.getElementById("focusInput");
    const charCount        = document.getElementById("charCount");
    const fetchBtn         = document.getElementById("fetchBtn");
    const summarizeBtn     = document.getElementById("summarizeBtn");
    const loadingEl        = document.getElementById("loading");
    const errorBox         = document.getElementById("errorBox");
    const resultSection    = document.getElementById("resultSection");
    const memoryList       = document.getElementById("memoryList");
    const memoryCount      = document.getElementById("memoryCount");
    const refreshMemoryBtn = document.getElementById("refreshMemoryBtn");
    const clearMemoryBtn   = document.getElementById("clearMemoryBtn");
    // 文件上传相关
    const uploadZone       = document.getElementById("uploadZone");
    const fileInput        = document.getElementById("fileInput");
    const uploadStatus     = document.getElementById("uploadStatus");

    // ========== 1. 字数统计 ==========
    contentInput.addEventListener("input", () => {
        const count = contentInput.value.length;
        charCount.textContent = count;
        charCount.style.color = count > 0 && count < 50 ? "#e74c3c" : "#999";
    });

    // ========== 2. URL 抓取按钮 ==========
    fetchBtn.addEventListener("click", async () => {
        const url = urlInput.value.trim();
        if (!url) { showError("请输入文章链接"); return; }
        fetchBtn.disabled = true;
        fetchBtn.textContent = "抓取中...";
        hideError();
        try {
            const formData = new FormData();
            formData.append("url", url);
            formData.append("length", "中");
            const resp = await fetch("/summarize", { method: "POST", body: formData });
            const data = await resp.json();
            if (data.success) {
                contentInput.value = data.summary || data.title || "";
                contentInput.dispatchEvent(new Event("input"));
                // 抓取后刷新记忆
                refreshMemory();
            } else {
                showError(data.error || "抓取失败");
            }
        } catch (err) {
            showError("网络错误，请检查后端是否启动");
        } finally {
            fetchBtn.disabled = false;
            fetchBtn.textContent = "抓取";
        }
    });

    // ========== 3. 文件上传（点击 + 拖拽） ==========
    // 3a. 点击上传区域 → 触发文件选择
    uploadZone.addEventListener("click", () => {
        fileInput.click();
    });

    // 3b. 文件选择后自动上传
    fileInput.addEventListener("change", () => {
        if (fileInput.files.length > 0) {
            uploadFile(fileInput.files[0]);
        }
    });

    // 3c. 拖拽上传
    uploadZone.addEventListener("dragover", (e) => {
        e.preventDefault();
        uploadZone.classList.add("drag-over");
    });

    uploadZone.addEventListener("dragleave", () => {
        uploadZone.classList.remove("drag-over");
    });

    uploadZone.addEventListener("drop", (e) => {
        e.preventDefault();
        uploadZone.classList.remove("drag-over");
        const file = e.dataTransfer.files[0];
        if (file) uploadFile(file);
    });

    async function uploadFile(file) {
        // 前端格式校验
        const allowed = ["txt", "docx", "pdf", "pptx"];
        const ext = file.name.split(".").pop().toLowerCase();
        if (!allowed.includes(ext)) {
            showUploadStatus("不支持 ." + ext + " 格式", "error");
            return;
        }
        if (file.size > 10 * 1024 * 1024) {
            showUploadStatus("文件超过 10MB 限制", "error");
            return;
        }

        showUploadStatus("正在提取文字...", "loading");

        const formData = new FormData();
        formData.append("file", file);

        try {
            const resp = await fetch("/upload", { method: "POST", body: formData });
            const data = await resp.json();

            if (data.success) {
                // 提取成功 → 填入文本框
                contentInput.value = data.text;
                contentInput.dispatchEvent(new Event("input"));
                showUploadStatus(
                    "已提取 " + data.word_count + " 字  |  " + data.filename,
                    "success"
                );
            } else {
                showUploadStatus(data.error || "提取失败", "error");
            }
        } catch (err) {
            showUploadStatus("上传失败，请检查网络", "error");
        }
    }

    function showUploadStatus(msg, type) {
        uploadStatus.textContent = msg;
        uploadStatus.className = "upload-status " + type;
        uploadStatus.style.display = "block";
    }

    // ========== 4. 生成摘要（含 focus + context） ==========
    summarizeBtn.addEventListener("click", async () => {
        const content = contentInput.value.trim();
        const url = urlInput.value.trim();
        if (!content && !url) {
            showError("请粘贴文章内容或输入文章链接");
            return;
        }

        const lengthRadio = document.querySelector('input[name="length"]:checked');
        const length = lengthRadio ? lengthRadio.value : "中";
        const focus = focusInput.value.trim();  // 定制方向

        // 显示加载
        summarizeBtn.disabled = true;
        loadingEl.style.display = "block";
        resultSection.style.display = "none";
        hideError();
        loadingEl.scrollIntoView({ behavior: "smooth" });

        try {
            const formData = new FormData();
            formData.append("content", content);
            formData.append("url", url);
            formData.append("length", length);
            if (focus) formData.append("focus", focus);  // 传递定制方向

            const resp = await fetch("/summarize", { method: "POST", body: formData });
            const data = await resp.json();

            if (data.success) {
                displayResult(data);
                refreshMemory();  // 刷新右侧记忆面板
            } else {
                showError(data.error || "生成摘要失败");
            }
        } catch (err) {
            showError("网络错误，请确认后端服务已启动");
        } finally {
            summarizeBtn.disabled = false;
            loadingEl.style.display = "none";
        }
    });

    // ========== 4. 显示结果（含 focus 徽章） ==========
    function displayResult(data) {
        document.getElementById("titleBadge").textContent =
            "📄 " + (data.title || "文章");
        document.getElementById("wordsBadge").textContent =
            "📊 原文字数: " + (data.word_count || 0);

        // 显示定制方向徽章
        const focusBadge = document.getElementById("focusBadge");
        if (data.focus) {
            focusBadge.textContent = "🎯 侧重: " + data.focus;
            focusBadge.style.display = "inline-block";
        } else {
            focusBadge.style.display = "none";
        }

        document.getElementById("summaryText").textContent = data.summary || "";

        const pointsList = document.getElementById("keyPointsList");
        pointsList.innerHTML = "";
        if (data.key_points && data.key_points.length > 0) {
            data.key_points.forEach(point => {
                const li = document.createElement("li");
                li.textContent = point;
                pointsList.appendChild(li);
            });
        }

        resultSection.style.display = "block";
        resultSection.scrollIntoView({ behavior: "smooth" });
    }

    // ========== 5. 记忆面板：刷新 ==========
    async function refreshMemory() {
        try {
            const resp = await fetch("/memory");
            const data = await resp.json();
            memoryCount.textContent = data.count + " 篇";
            renderMemoryList(data.memory);
        } catch (err) {
            // 静默失败
        }
    }

    function renderMemoryList(memories) {
        if (!memories || memories.length === 0) {
            memoryList.innerHTML = '<p class="memory-empty">暂无记忆，总结第一篇文章后这里会出现历史记录</p>';
            memoryCount.textContent = "0 篇";
            return;
        }
        let html = "";
        memories.slice().reverse().forEach(m => {
            const title = escapeHtml(m.title || "无标题");
            const summary = escapeHtml((m.summary || "").substring(0, 80));
            const time = escapeHtml(m.timestamp || "");
            html += `
                <div class="memory-item" title="${escapeHtml(m.summary || '')}">
                    <div class="memory-item-title">${title}</div>
                    <div class="memory-item-summary">${summary}...</div>
                    <div class="memory-item-time">${time}</div>
                </div>
            `;
        });
        memoryList.innerHTML = html;
    }

    function escapeHtml(str) {
        const div = document.createElement("div");
        div.textContent = str;
        return div.innerHTML;
    }

    // ========== 6. 记忆面板：清空 ==========
    clearMemoryBtn.addEventListener("click", async () => {
        if (!confirm("确定清空所有上下文记忆吗？")) return;
        try {
            await fetch("/memory/clear", { method: "POST" });
            refreshMemory();
            showToast("记忆已清空");
        } catch (err) {
            showToast("清空失败");
        }
    });

    refreshMemoryBtn.addEventListener("click", refreshMemory);

    // ========== 7. 显示/隐藏错误 ==========
    function showError(msg) {
        errorBox.textContent = "⚠️ " + msg;
        errorBox.style.display = "block";
        errorBox.scrollIntoView({ behavior: "smooth" });
    }
    function hideError() {
        errorBox.style.display = "none";
    }

    // ========== 8. Ctrl+Enter 提交 ==========
    contentInput.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
            e.preventDefault();
            summarizeBtn.click();
        }
    });

    // ========== 9. 页面加载时刷新记忆 ==========
    refreshMemory();
});

// ========== 全局工具函数 ==========

function copyText(elementId) {
    const el = document.getElementById(elementId);
    if (!el) return;
    const text = el.textContent;
    navigator.clipboard.writeText(text).then(() => showToast("已复制"))
        .catch(() => {
            const ta = document.createElement("textarea");
            ta.value = text;
            document.body.appendChild(ta);
            ta.select();
            document.execCommand("copy");
            document.body.removeChild(ta);
            showToast("已复制");
        });
}

function copyAll() {
    const summary = document.getElementById("summaryText").textContent;
    const points = document.getElementById("keyPointsList").textContent;
    navigator.clipboard.writeText("【摘要】\n" + summary + "\n\n【关键要点】\n" + points)
        .then(() => showToast("全部内容已复制"));
}

function showToast(msg) {
    const existing = document.querySelector(".toast");
    if (existing) existing.remove();
    const toast = document.createElement("div");
    toast.className = "toast";
    toast.textContent = msg;
    toast.style.cssText = `
        position:fixed; bottom:30px; left:50%; transform:translateX(-50%);
        background:#333; color:white; padding:10px 24px;
        border-radius:24px; font-size:14px; z-index:9999;
        animation: fadeIn 0.3s ease; pointer-events:none;
    `;
    document.body.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = "0";
        toast.style.transition = "opacity 0.3s";
        setTimeout(() => toast.remove(), 300);
    }, 2000);
}
