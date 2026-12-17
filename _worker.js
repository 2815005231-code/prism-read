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
        const { word, sentence } = await request.json();
        const cleanWord = String(word || "").trim().slice(0, 48);
        const cleanSent = String(sentence || "").trim().slice(0, 500);
        if (!cleanWord) {
          return jsonResp({ error: "Missing word" }, 400);
        }

        const apiKey = env.LLM_API_KEY;
        const baseUrl = (env.LLM_BASE_URL || "https://open.bigmodel.cn/api/paas/v4").replace(/\/+$/, "");
        const model = env.LLM_MODEL || "glm-4-flash";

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
        const data = await resp.json();
        const raw = (data?.choices?.[0]?.message?.content || "{}")
          .replace(/^```json\s*|\s*```$/g, "")
          .trim();
        return jsonResp(JSON.parse(raw));
      } catch (err) {
        return jsonResp({ error: "词典解析服务暂时繁忙，请稍后重试。" }, 500);
      }
    }

    return env.ASSETS.fetch(request);
  },
};

function jsonResp(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}
