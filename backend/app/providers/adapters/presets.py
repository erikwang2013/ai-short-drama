# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Mainstream LLM provider presets for admin configuration.

Model keys are examples only; admins can edit them when creating provider models.
"""

from typing import Any

PROVIDER_PRESETS: list[dict[str, Any]] = [
    {
        "code": "openai",
        "name": "OpenAI",
        "name_zh": "OpenAI",
        "adapter": "openai_compatible",
        "base_url": "https://api.openai.com/v1",
        "credential_ref": "env:OPENAI_API_KEY",
        "default_models": [
            {"model_key": "gpt-4o-mini", "display_name": "GPT-4o mini", "kind": "llm"},
            {"model_key": "gpt-4o", "display_name": "GPT-4o", "kind": "llm"},
        ],
        "docs_url": "https://platform.openai.com/docs/api-reference",
        "notes": "OpenAI-compatible endpoint",
    },
    {
        "code": "anthropic",
        "name": "Anthropic Claude",
        "name_zh": "Anthropic Claude",
        "adapter": "anthropic",
        "base_url": "https://api.anthropic.com",
        "credential_ref": "env:ANTHROPIC_API_KEY",
        "default_models": [
            {
                "model_key": "claude-sonnet-4-20250514",
                "display_name": "Claude Sonnet 4",
                "kind": "llm",
            },
            {
                "model_key": "claude-3-5-haiku-20241022",
                "display_name": "Claude 3.5 Haiku",
                "kind": "llm",
            },
        ],
        "docs_url": "https://docs.anthropic.com/en/api/messages",
        "notes": "Anthropic Messages API",
    },
    {
        "code": "gemini",
        "name": "Google Gemini",
        "name_zh": "谷歌 Gemini",
        "adapter": "gemini",
        "base_url": "https://generativelanguage.googleapis.com",
        "credential_ref": "env:GEMINI_API_KEY",
        "default_models": [
            {"model_key": "gemini-2.0-flash", "display_name": "Gemini 2.0 Flash", "kind": "llm"},
            {"model_key": "gemini-1.5-pro", "display_name": "Gemini 1.5 Pro", "kind": "llm"},
        ],
        "docs_url": "https://ai.google.dev/gemini-api/docs",
        "notes": "Google Generative Language API",
    },
    {
        "code": "deepseek",
        "name": "DeepSeek",
        "name_zh": "深度求索 DeepSeek",
        "adapter": "openai_compatible",
        "base_url": "https://api.deepseek.com/v1",
        "credential_ref": "env:DEEPSEEK_API_KEY",
        "default_models": [
            {"model_key": "deepseek-chat", "display_name": "DeepSeek Chat", "kind": "llm"},
            {"model_key": "deepseek-reasoner", "display_name": "DeepSeek Reasoner", "kind": "llm"},
        ],
        "docs_url": "https://api-docs.deepseek.com/",
        "notes": "OpenAI-compatible endpoint",
    },
    {
        "code": "qwen",
        "name": "Qwen",
        "name_zh": "通义千问 Qwen",
        "adapter": "openai_compatible",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "credential_ref": "env:DASHSCOPE_API_KEY",
        "default_models": [
            {"model_key": "qwen-plus", "display_name": "Qwen Plus", "kind": "llm"},
            {"model_key": "qwen-max", "display_name": "Qwen Max", "kind": "llm"},
            {"model_key": "qwen-turbo", "display_name": "Qwen Turbo", "kind": "llm"},
        ],
        "docs_url": "https://help.aliyun.com/zh/model-studio/developer-reference/compatibility-of-openai-with-dashscope",
        "notes": "OpenAI-compatible endpoint",
    },
    {
        "code": "zhipu",
        "name": "Zhipu GLM",
        "name_zh": "智谱 GLM",
        "adapter": "openai_compatible",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "credential_ref": "env:ZHIPU_API_KEY",
        "default_models": [
            {"model_key": "glm-4-plus", "display_name": "GLM-4 Plus", "kind": "llm"},
            {"model_key": "glm-4-flash", "display_name": "GLM-4 Flash", "kind": "llm"},
        ],
        "docs_url": "https://docs.bigmodel.cn/",
        "notes": "OpenAI-compatible endpoint",
    },
    {
        "code": "moonshot",
        "name": "Moonshot Kimi",
        "name_zh": "月之暗面 Kimi",
        "adapter": "openai_compatible",
        "base_url": "https://api.moonshot.cn/v1",
        "credential_ref": "env:MOONSHOT_API_KEY",
        "default_models": [
            {"model_key": "moonshot-v1-8k", "display_name": "Moonshot v1 8K", "kind": "llm"},
            {"model_key": "moonshot-v1-32k", "display_name": "Moonshot v1 32K", "kind": "llm"},
        ],
        "docs_url": "https://platform.moonshot.cn/docs",
        "notes": "OpenAI-compatible endpoint",
    },
    {
        "code": "doubao",
        "name": "Doubao (Volc Ark)",
        "name_zh": "字节豆包 火山方舟",
        "adapter": "openai_compatible",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "credential_ref": "env:ARK_API_KEY",
        "default_models": [
            {"model_key": "doubao-pro-32k", "display_name": "Doubao Pro 32K", "kind": "llm"},
            {"model_key": "doubao-lite-32k", "display_name": "Doubao Lite 32K", "kind": "llm"},
        ],
        "docs_url": "https://www.volcengine.com/docs/82379",
        "notes": "OpenAI-compatible endpoint; model keys may be Ark endpoint IDs",
    },
    {
        "code": "minimax",
        "name": "MiniMax",
        "name_zh": "MiniMax 海螺",
        "adapter": "openai_compatible",
        "base_url": "https://api.minimax.chat/v1",
        "credential_ref": "env:MINIMAX_API_KEY",
        "default_models": [
            {"model_key": "MiniMax-Text-01", "display_name": "MiniMax Text 01", "kind": "llm"},
            {"model_key": "abab6.5s-chat", "display_name": "abab6.5s Chat", "kind": "llm"},
        ],
        "docs_url": "https://platform.minimaxi.com/document",
        "notes": "OpenAI-compatible endpoint",
    },
    {
        "code": "baidu",
        "name": "Baidu ERNIE",
        "name_zh": "百度文心 ERNIE",
        "adapter": "openai_compatible",
        "base_url": "https://qianfan.baidubce.com/v2",
        "credential_ref": "env:QIANFAN_API_KEY",
        "default_models": [
            {
                "model_key": "ernie-4.0-turbo-8k",
                "display_name": "ERNIE 4.0 Turbo 8K",
                "kind": "llm",
            },
            {"model_key": "ernie-3.5-8k", "display_name": "ERNIE 3.5 8K", "kind": "llm"},
        ],
        "docs_url": "https://cloud.baidu.com/doc/WENXINWORKSHOP/index.html",
        "notes": "OpenAI-compatible endpoint",
    },
]
