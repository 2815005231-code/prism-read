/**
 * Prism Read v3.0 — Cloudflare Pages Functions 边缘智能伴读接口
 * 100% 接入国产备案大模型（OpenAI 兼容协议）：
 *   - 智谱 AI（默认免费档）: LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4  LLM_MODEL=glm-4-flash
 *   - DeepSeek:            LLM_BASE_URL=https://api.deepseek.com/v1             LLM_MODEL=deepseek-chat
 *   - 阿里云百炼 (通义千问): LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1  LLM_MODEL=qwen-turbo
 *   - 字节火山方舟 (豆包):   LLM_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
 */

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/api/dict" && request.method === "POST") {
      try {
        const body = await request.json();
        const mode = String(body?.mode || "word").trim();
        const apiKey = env.LLM_API_KEY;
        const baseUrl = (env.LLM_BASE_URL || "https://open.bigmodel.cn/api/paas/v4").replace(/\/+$/, "");
        const model = env.LLM_MODEL || "glm-4-flash";

        if (mode === "paragraph") {
          const cleanText = String(body?.text || "").trim().slice(0, 1200);
          const needZh = body?.needZh !== false;
          if (!cleanText) {
            return jsonResp({ error: "Missing paragraph text" }, 400);
          }
          if (!apiKey) {
            return jsonResp({
              error: "未配置国产大模型 LLM_API_KEY，可点击降级离线词典补全",
              code: "LLM_UNAVAILABLE",
            }, 503);
          }

          const zhRule = needZh
            ? `"zh":"自然流畅的简体中文译文"`
            : `"zh":""`;
          const paraPrompt = `你是英语精读助教。请对下面英文段落仅返回纯JSON（不要markdown代码块或多余解释）：
{${zhRule},"syntaxNote":"用简体中文一句话拆解本段最核心长难句的主干与从句结构(<=70字)","keyClause":"摘录原段中最值得精读的1个从句或地道搭配片段"}
段落：${cleanText}`;

          const resp = await fetch(`${baseUrl}/chat/completions`, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Authorization": `Bearer ${apiKey}`,
            },
            body: JSON.stringify({
              model,
              temperature: 0.15,
              max_tokens: 420,
              messages: [{ role: "user", content: paraPrompt }],
            }),
          });
          if (!resp.ok) {
            return jsonResp({ error: `边缘大模型响应异常 (${resp.status})`, code: "LLM_HTTP_ERROR" }, 502);
          }
          const data = await resp.json();
          const parsed = extractJsonObject(data?.choices?.[0]?.message?.content || "");
          if (!parsed || typeof parsed !== "object") {
            return jsonResp({ error: "段落解析结果格式异常，请重试或降级离线补全", code: "LLM_PARSE_ERROR" }, 502);
          }
          return jsonResp({
            zh: String(parsed.zh || "").trim(),
            syntaxNote: String(parsed.syntaxNote || "").trim(),
            keyClause: String(parsed.keyClause || "").trim(),
          });
        }

        const cleanWord = String(body?.word || "").trim().slice(0, 48);
        const cleanSent = String(body?.sentence || "").trim().slice(0, 500);
        if (!cleanWord) {
          return jsonResp({ error: "Missing word" }, 400);
        }

        if (!apiKey) {
          return jsonResp({
            word: cleanWord,
            phonetic: "",
            pos: "语境词",
            zh: "请配置国产大模型环境变量 LLM_API_KEY 以启用实时语境释义与长难句拆解",
            enDef: "Contextual definition powered by domestic LLM API.",
            clauseHint: "配置智谱 GLM-4-Flash（免费）或 DeepSeek 后，将自动剖析当前句子的主谓宾与从句结构。",
          });
        }

        const prompt = `你是英语助教。对语境句中 "${cleanWord}" 仅返回纯JSON（无代码块）：
{"word":"${cleanWord}","phonetic":"美式音标","pos":"词性","zh":"结合语境的最贴切简体中文释义(<=15字)","enDef":"简明英文解释(<=15词)","clauseHint":"严格用简短简体中文，一句话点破该词在句中的语法或搭配亮点(<=30字)"}
句：${cleanSent}`;

        const resp = await fetch(`${baseUrl}/chat/completions`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Authorization": `Bearer ${apiKey}`,
          },
          body: JSON.stringify({
            model,
            temperature: 0.1,
            max_tokens: 160,
            messages: [{ role: "user", content: prompt }],
          }),
        });
        if (!resp.ok) {
          return jsonResp({ error: `边缘词典响应异常 (${resp.status})`, code: "LLM_HTTP_ERROR" }, 502);
        }
        const data = await resp.json();
        const parsed = extractJsonObject(data?.choices?.[0]?.message?.content || "");
        if (!parsed || typeof parsed !== "object") {
          return jsonResp({ error: "词典解析结果格式异常，请稍后重试。", code: "LLM_PARSE_ERROR" }, 502);
        }
        return jsonResp(parsed);
      } catch (err) {
        return jsonResp({ error: "词典解析服务暂时繁忙，请稍后重试。" }, 500);
      }
    }

    return env.ASSETS.fetch(request);
  },
};

function extractJsonObject(text) {
  const cleaned = String(text || "")
    .replace(/^```json\s*|^```\s*|\s*```$/gi, "")
    .trim();
  try {
    return JSON.parse(cleaned);
  } catch (e) {
    const start = cleaned.indexOf("{");
    const end = cleaned.lastIndexOf("}");
    if (start !== -1 && end > start) {
      try {
        return JSON.parse(cleaned.slice(start, end + 1));
      } catch (e2) {
        return null;
      }
    }
    return null;
  }
}

function jsonResp(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}
