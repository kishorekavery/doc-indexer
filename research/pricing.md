##Here’s a concise table with the main multimodal models to test for engineering diagrams, with current token prices (US East for Bedrock, global for OpenAI; all per 1M tokens).

OpenAI (ChatGPT API) – Vision Models
Model	Input $/1M	Output $/1M	Notes 
GPT‑4o	2.50	10.00	Strong general multimodal, good on diagrams.
GPT‑4o‑mini	0.15	0.60	Cheap, still decent for simpler diagrams.
GPT‑4.1 nano	0.10	0.40	Lowest‑cost, good for high‑volume/basic tasks.
GPT‑4.1 mini	0.40	1.60	Mid‑range; better reasoning than 4o‑mini.
GPT‑5 mini	0.25	2.00	Budget “flagship”; strong reasoning.
(Batch API and cached tokens can cut these roughly in half for some workloads.)

AWS Bedrock – Anthropic & Amazon (Vision-Capable)
Model	Provider	Input $/1M	Output $/1M	Notes 
Claude 3 Haiku	Anthropic	0.25	1.25	Fast, good visual + text.
Claude 3.5 Sonnet / Sonnet 4.5+	Anthropic	3.00–6.00	15.00–30.00	Very strong reasoning, expensive.
Nova Micro	Amazon	0.035	0.14	Ultra‑cheap, basic multimodal.
Nova Lite	Amazon	~0.20	~0.80	Balanced cost/quality.
Nova Pro	Amazon	0.80	3.20	Strong multimodal, good diagrams.

AWS Bedrock – Other Multimodal Models
Model	Provider	Input $/1M	Output $/1M	Notes 
Model	Provider	Input $/1M	Output $/1M	Notes 
Gemma 3 4B	Google	0.04	0.08	Very cheap baseline.
Ministral 3B 3.0	Mistral	0.10	0.10	Small, multimodal.
Ministral 8B 3.0	Mistral	0.15	0.15	Better quality, still cheap.
Ministral 14B 3.0	Mistral	0.20	0.20	Solid mid‑size model.
Mistral Large 3 / Pixtral	Mistral	0.50	1.50	Strong vision-language.
Nemotron Nano 2 VL	NVIDIA	0.20	0.60	Vision‑language tuned.
Qwen3 VL 235B	Qwen	~0.53	~2.66	Large, strong VL.


If you just want a minimal test set across both platforms with pricing in mind:

OpenAI: GPT‑4o, GPT‑4o‑mini, GPT‑5 mini.

Bedrock: Gemma 3 4B, Ministral 14B 3.0, Claude 3 Haiku, Nova Pro.

