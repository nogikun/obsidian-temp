{
  "openAIApiKey": "${COPILOT_OPENAI_API_KEY}",
  "openAIOrgId": "",
  "anthropicApiKey": "${COPILOT_ANTHROPIC_API_KEY}",
  "googleApiKey": "${COPILOT_GOOGLE_API_KEY}",
  "openRouterAiApiKey": "${COPILOT_OPENROUTER_API_KEY}",
  "xaiApiKey": "${COPILOT_XAI_API_KEY}",
  "deepseekApiKey": "${COPILOT_DEEPSEEK_API_KEY}",
  "cohereApiKey": "${COPILOT_COHERE_API_KEY}",
  "groqApiKey": "${COPILOT_GROQ_API_KEY}",
  "mistralApiKey": "${COPILOT_MISTRAL_API_KEY}",
  "huggingfaceApiKey": "${COPILOT_HUGGINGFACE_API_KEY}",
  "azureOpenAIApiKey": "",
  "azureOpenAIApiInstanceName": "",
  "azureOpenAIApiDeploymentName": "",
  "azureOpenAIApiVersion": "",
  "azureOpenAIApiEmbeddingDeploymentName": "",
  "amazonBedrockApiKey": "",
  "amazonBedrockRegion": "",
  "siliconflowApiKey": "",
  "plusLicenseKey": "",

  "defaultChainType": "llm_chain",
  "defaultModelKey": "${COPILOT_DEFAULT_MODEL_KEY}",
  "embeddingModelKey": "${COPILOT_EMBEDDING_MODEL_KEY}",
  "temperature": 0.1,
  "maxTokens": 6000,
  "contextTurns": 15,
  "userSystemPrompt": "",
  "openAIProxyBaseUrl": "",
  "openAIEmbeddingProxyBaseUrl": "",
  "stream": true,

  "defaultSaveFolder": "copilot/copilot-conversations",
  "defaultConversationTag": "copilot-conversation",
  "customPromptsFolder": "copilot/copilot-custom-prompts",
  "userSystemPromptsFolder": "copilot/system-prompts",
  "memoryFolderName": "copilot/memory",
  "qaExclusions": "copilot",
  "qaInclusions": "",
  "autosaveChat": true,
  "generateAIChatTitleOnSave": true,
  "includeActiveNoteAsContext": true,
  "defaultOpenArea": "view",
  "defaultSendShortcut": "enter",
  "defaultConversationNoteName": "{$topic}@{$date}_{$time}",

  "indexVaultToVectorStore": "ON MODE SWITCH",
  "chatNoteContextPath": "",
  "chatNoteContextTags": [],
  "enableIndexSync": true,
  "debug": false,
  "enableEncryption": false,
  "maxSourceChunks": 15,
  "enableInlineCitations": true,
  "embeddingRequestsPerMin": 60,
  "embeddingBatchSize": 16,
  "disableIndexOnMobile": true,
  "showSuggestedPrompts": true,
  "showRelevantNotes": true,
  "numPartitions": 1,
  "lexicalSearchRamLimit": 100,
  "promptUsageTimestamps": {},
  "promptSortStrategy": "timestamp",
  "inlineEditCommands": [],
  "projectList": [],
  "passMarkdownImages": true,
  "enableAutonomousAgent": true,
  "enableCustomPromptTemplating": true,
  "enableSemanticSearchV3": true,
  "enableLexicalBoosts": true,
  "suggestedDefaultCommands": true,
  "autonomousAgentMaxIterations": 4,
  "autonomousAgentEnabledToolIds": [
    "localSearch",
    "readNote",
    "webSearch",
    "pomodoro",
    "youtubeTranscription",
    "writeFile",
    "editFile",
    "updateMemory"
  ],
  "reasoningEffort": "low",
  "verbosity": "medium",
  "enableRecentConversations": true,
  "maxRecentConversations": 30,
  "enableSavedMemory": true,
  "quickCommandIncludeNoteContext": true,
  "autoIncludeTextSelection": false,
  "autoAddActiveContentToContext": true,
  "autoCompactThreshold": 128000,
  "autoAddSelectionToContext": false,
  "autoAcceptEdits": true,
  "chatHistorySortStrategy": "recent",
  "projectListSortStrategy": "recent",
  "enableMiyo": false,
  "selfHostSearchProvider": "firecrawl",
  "miyoRemoteVaultPath": "",

  "activeModels": [
    {
      "name": "gpt-5.4",
      "provider": "openai",
      "enabled": true,
      "isBuiltIn": true,
      "core": true,
      "capabilities": ["vision"]
    },
    {
      "name": "gpt-5-mini",
      "provider": "openai",
      "enabled": true,
      "isBuiltIn": true,
      "core": true,
      "capabilities": ["vision"]
    },
    {
      "name": "gpt-4.1",
      "provider": "openai",
      "enabled": true,
      "isBuiltIn": true,
      "core": true,
      "projectEnabled": true,
      "capabilities": ["vision"]
    },
    {
      "name": "gpt-4.1-mini",
      "provider": "openai",
      "enabled": true,
      "isBuiltIn": true,
      "core": true,
      "projectEnabled": true,
      "capabilities": ["vision"]
    },
    {
      "name": "claude-sonnet-4-20250514",
      "provider": "anthropic",
      "enabled": true,
      "isBuiltIn": true,
      "capabilities": ["reasoning", "vision"]
    },
    {
      "name": "gemini-2.5-flash",
      "provider": "google",
      "enabled": true,
      "isBuiltIn": true,
      "projectEnabled": true,
      "capabilities": ["vision"]
    },
    {
      "name": "gemini-2.5-flash-lite",
      "provider": "google",
      "enabled": true,
      "isBuiltIn": true,
      "projectEnabled": true,
      "capabilities": ["vision"]
    },
    {
      "name": "gemini-2.5-pro",
      "provider": "google",
      "enabled": true,
      "isBuiltIn": true,
      "projectEnabled": true,
      "capabilities": ["vision"]
    },
    {
      "name": "google/gemini-2.5-flash",
      "provider": "openrouterai",
      "enabled": true,
      "isBuiltIn": true,
      "core": true,
      "projectEnabled": true,
      "capabilities": ["vision"]
    },
    {
      "name": "google/gemini-2.5-pro",
      "provider": "openrouterai",
      "enabled": true,
      "isBuiltIn": true,
      "core": true,
      "projectEnabled": true,
      "capabilities": ["vision"]
    },
    {
      "name": "x-ai/grok-4-fast",
      "provider": "openrouterai",
      "enabled": true,
      "isBuiltIn": true,
      "core": false,
      "projectEnabled": true,
      "capabilities": ["vision"]
    },
    {
      "name": "deepseek-chat",
      "provider": "deepseek",
      "enabled": true,
      "isBuiltIn": true
    },
    {
      "name": "deepseek-reasoner",
      "provider": "deepseek",
      "enabled": true,
      "isBuiltIn": true,
      "capabilities": ["reasoning"]
    },
    {
      "$comment": "自前の OpenAI 互換エンドポイント（LiteLLM / Ollama / vLLM 等）。COPILOT_CUSTOM_MODEL_NAME が空ならセットアップ時にこのエントリごと削除される。",
      "name": "${COPILOT_CUSTOM_MODEL_NAME}",
      "provider": "3rd party (openai-format)",
      "enabled": true,
      "isBuiltIn": false,
      "baseUrl": "${COPILOT_CUSTOM_BASE_URL}",
      "apiKey": "${COPILOT_CUSTOM_API_KEY}",
      "isEmbeddingModel": false,
      "capabilities": ["reasoning", "vision", "websearch"],
      "stream": true,
      "openAIOrgId": "",
      "enableCors": true,
      "topP": 0.9
    }
  ],

  "activeEmbeddingModels": [
    {
      "name": "text-embedding-3-small",
      "provider": "openai",
      "enabled": true,
      "isBuiltIn": true,
      "isEmbeddingModel": true,
      "core": true
    },
    {
      "name": "text-embedding-3-large",
      "provider": "openai",
      "enabled": true,
      "isBuiltIn": true,
      "isEmbeddingModel": true
    },
    {
      "name": "text-embedding-004",
      "provider": "google",
      "enabled": true,
      "isBuiltIn": true,
      "isEmbeddingModel": true
    },
    {
      "name": "gemini-embedding-001",
      "provider": "google",
      "enabled": true,
      "isBuiltIn": true,
      "isEmbeddingModel": true,
      "core": true
    },
    {
      "name": "openai/text-embedding-3-small",
      "provider": "openrouterai",
      "enabled": true,
      "isBuiltIn": true,
      "isEmbeddingModel": true,
      "core": true
    },
    {
      "name": "embed-multilingual-light-v3.0",
      "provider": "cohereai",
      "enabled": true,
      "isBuiltIn": true,
      "isEmbeddingModel": true
    }
  ]
}
