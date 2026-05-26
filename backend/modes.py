"""Agent mode presets — defines which model each agent uses per mode."""

MODE_PRESETS = {
    "web": {
        "label": "웹개발",
        "description": "웹사이트/웹앱 개발 최적화",
        "agents": {
            "pm":        {"model": "claude-haiku-4-5-20251001", "name": "PM Agent",        "role": "Project Manager"},
            "architect": {"model": "claude-sonnet-4-6",         "name": "Architect Agent",  "role": "System Architect"},
            "developer": {"model": "claude-opus-4-6",           "name": "Developer Agent",  "role": "Full-Stack Developer"},
            "qa":        {"model": "claude-haiku-4-5-20251001", "name": "QA Agent",         "role": "Quality Assurance"},
        },
        "cost_per_turn": "$0.066 (85원)",
    },
    "app": {
        "label": "앱개발",
        "description": "모바일/데스크톱 앱 개발 최적화",
        "agents": {
            "pm":        {"model": "claude-sonnet-4-6",  "name": "PM Agent",        "role": "Project Manager"},
            "architect": {"model": "claude-opus-4-6",    "name": "Architect Agent",  "role": "System Architect"},
            "developer": {"model": "claude-opus-4-6",    "name": "Developer Agent",  "role": "Full-Stack Developer"},
            "qa":        {"model": "claude-sonnet-4-6",  "name": "QA Agent",         "role": "QA Engineer"},
        },
        "cost_per_turn": "$0.153 (200원)",
    },
    "writing": {
        "label": "글쓰기",
        "description": "웹소설/콘텐츠 작성 최적화",
        "agents": {
            "pm":        {"model": "claude-sonnet-4-6",         "name": "편집장 Agent",    "role": "Editor-in-Chief"},
            "architect": {"model": "claude-opus-4-6",           "name": "세계관 Agent",    "role": "World Builder"},
            "developer": {"model": "claude-opus-4-6",           "name": "작가 Agent",      "role": "Writer"},
            "qa":        {"model": "claude-haiku-4-5-20251001", "name": "교정 Agent",      "role": "Proofreader"},
        },
        "cost_per_turn": "$0.12 (155원)",
    },
    "budget": {
        "label": "절약",
        "description": "최저 비용 모드",
        "agents": {
            "pm":        {"model": "claude-haiku-4-5-20251001", "name": "PM Agent",        "role": "Project Manager"},
            "architect": {"model": "claude-haiku-4-5-20251001", "name": "Architect Agent",  "role": "System Architect"},
            "developer": {"model": "claude-haiku-4-5-20251001", "name": "Developer Agent",  "role": "Full-Stack Developer"},
            "qa":        {"model": "claude-haiku-4-5-20251001", "name": "QA Agent",         "role": "Quality Assurance"},
        },
        "cost_per_turn": "$0.01 (13원)",
    },
    "sonnet": {
        "label": "균형",
        "description": "비용/성능 균형 모드",
        "agents": {
            "pm":        {"model": "claude-sonnet-4-6", "name": "PM Agent",        "role": "Project Manager"},
            "architect": {"model": "claude-sonnet-4-6", "name": "Architect Agent",  "role": "System Architect"},
            "developer": {"model": "claude-sonnet-4-6", "name": "Developer Agent",  "role": "Full-Stack Developer"},
            "qa":        {"model": "claude-sonnet-4-6", "name": "QA Agent",         "role": "Quality Assurance"},
        },
        "cost_per_turn": "$0.035 (45원)",
    },
    "max": {
        "label": "최고성능",
        "description": "전부 Opus — 최고 품질",
        "agents": {
            "pm":        {"model": "claude-opus-4-6", "name": "PM Agent",        "role": "Project Manager"},
            "architect": {"model": "claude-opus-4-6", "name": "Architect Agent",  "role": "System Architect"},
            "developer": {"model": "claude-opus-4-6", "name": "Developer Agent",  "role": "Full-Stack Developer"},
            "qa":        {"model": "claude-opus-4-6", "name": "QA Agent",         "role": "Quality Assurance"},
        },
        "cost_per_turn": "$0.17 (220원)",
    },
}
