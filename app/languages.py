"""Language metadata shared by the GUI and pipeline."""
from __future__ import annotations

import re

# Mirrors faster_whisper.tokenizer._LANGUAGE_CODES.
WHISPER_CODES: tuple[str, ...] = (
    "af", "am", "ar", "as", "az", "ba", "be", "bg", "bn", "bo", "br", "bs", "ca",
    "cs", "cy", "da", "de", "el", "en", "es", "et", "eu", "fa", "fi", "fo", "fr",
    "gl", "gu", "ha", "haw", "he", "hi", "hr", "ht", "hu", "hy", "id", "is", "it",
    "ja", "jw", "ka", "kk", "km", "kn", "ko", "la", "lb", "ln", "lo", "lt", "lv",
    "mg", "mi", "mk", "ml", "mn", "mr", "ms", "mt", "my", "ne", "nl", "nn", "no",
    "oc", "pa", "pl", "ps", "pt", "ro", "ru", "sa", "sd", "si", "sk", "sl", "sn",
    "so", "sq", "sr", "su", "sv", "sw", "ta", "te", "tg", "th", "tk", "tl", "tr",
    "tt", "uk", "ur", "uz", "vi", "yi", "yo", "zh", "yue",
)

LANGUAGE_NAMES_EN: dict[str, str] = {
    "af": "Afrikaans", "am": "Amharic", "ar": "Arabic", "as": "Assamese",
    "az": "Azerbaijani", "ba": "Bashkir", "be": "Belarusian", "bg": "Bulgarian",
    "bn": "Bengali", "bo": "Tibetan", "br": "Breton", "bs": "Bosnian",
    "ca": "Catalan", "cs": "Czech", "cy": "Welsh", "da": "Danish", "de": "German",
    "el": "Greek", "en": "English", "es": "Spanish", "et": "Estonian",
    "eu": "Basque", "fa": "Persian", "fi": "Finnish", "fo": "Faroese",
    "fr": "French", "gl": "Galician", "gu": "Gujarati", "ha": "Hausa",
    "haw": "Hawaiian", "he": "Hebrew", "hi": "Hindi", "hr": "Croatian",
    "ht": "Haitian Creole", "hu": "Hungarian", "hy": "Armenian",
    "id": "Indonesian", "is": "Icelandic", "it": "Italian", "ja": "Japanese",
    "jw": "Javanese", "ka": "Georgian", "kk": "Kazakh", "km": "Khmer",
    "kn": "Kannada", "ko": "Korean", "la": "Latin", "lb": "Luxembourgish",
    "ln": "Lingala", "lo": "Lao", "lt": "Lithuanian", "lv": "Latvian",
    "mg": "Malagasy", "mi": "Maori", "mk": "Macedonian", "ml": "Malayalam",
    "mn": "Mongolian", "mr": "Marathi", "ms": "Malay", "mt": "Maltese",
    "my": "Burmese", "ne": "Nepali", "nl": "Dutch", "nn": "Norwegian Nynorsk",
    "no": "Norwegian", "oc": "Occitan", "pa": "Punjabi", "pl": "Polish",
    "ps": "Pashto", "pt": "Portuguese", "ro": "Romanian", "ru": "Russian",
    "sa": "Sanskrit", "sd": "Sindhi", "si": "Sinhala", "sk": "Slovak",
    "sl": "Slovenian", "sn": "Shona", "so": "Somali", "sq": "Albanian",
    "sr": "Serbian", "su": "Sundanese", "sv": "Swedish", "sw": "Swahili",
    "ta": "Tamil", "te": "Telugu", "tg": "Tajik", "th": "Thai", "tk": "Turkmen",
    "tl": "Tagalog", "tr": "Turkish", "tt": "Tatar", "uk": "Ukrainian",
    "ur": "Urdu", "uz": "Uzbek", "vi": "Vietnamese", "yi": "Yiddish",
    "yo": "Yoruba", "zh": "Chinese", "yue": "Cantonese",
}

LANGUAGE_NAMES_ZH: dict[str, str] = {
    "af": "南非荷兰语", "am": "阿姆哈拉语", "ar": "阿拉伯语", "as": "阿萨姆语",
    "az": "阿塞拜疆语", "ba": "巴什基尔语", "be": "白俄罗斯语", "bg": "保加利亚语",
    "bn": "孟加拉语", "bo": "藏语", "br": "布列塔尼语", "bs": "波斯尼亚语",
    "ca": "加泰罗尼亚语", "cs": "捷克语", "cy": "威尔士语", "da": "丹麦语",
    "de": "德语", "el": "希腊语", "en": "英语", "es": "西班牙语",
    "et": "爱沙尼亚语", "eu": "巴斯克语", "fa": "波斯语", "fi": "芬兰语",
    "fo": "法罗语", "fr": "法语", "gl": "加利西亚语", "gu": "古吉拉特语",
    "ha": "豪萨语", "haw": "夏威夷语", "he": "希伯来语", "hi": "印地语",
    "hr": "克罗地亚语", "ht": "海地克里奥尔语", "hu": "匈牙利语", "hy": "亚美尼亚语",
    "id": "印尼语", "is": "冰岛语", "it": "意大利语", "ja": "日语",
    "jw": "爪哇语", "ka": "格鲁吉亚语", "kk": "哈萨克语", "km": "高棉语",
    "kn": "卡纳达语", "ko": "韩语", "la": "拉丁语", "lb": "卢森堡语",
    "ln": "林加拉语", "lo": "老挝语", "lt": "立陶宛语", "lv": "拉脱维亚语",
    "mg": "马尔加什语", "mi": "毛利语", "mk": "马其顿语", "ml": "马拉雅拉姆语",
    "mn": "蒙古语", "mr": "马拉地语", "ms": "马来语", "mt": "马耳他语",
    "my": "缅甸语", "ne": "尼泊尔语", "nl": "荷兰语", "nn": "新挪威语",
    "no": "挪威语", "oc": "奥克语", "pa": "旁遮普语", "pl": "波兰语",
    "ps": "普什图语", "pt": "葡萄牙语", "ro": "罗马尼亚语", "ru": "俄语",
    "sa": "梵语", "sd": "信德语", "si": "僧伽罗语", "sk": "斯洛伐克语",
    "sl": "斯洛文尼亚语", "sn": "绍纳语", "so": "索马里语", "sq": "阿尔巴尼亚语",
    "sr": "塞尔维亚语", "su": "巽他语", "sv": "瑞典语", "sw": "斯瓦希里语",
    "ta": "泰米尔语", "te": "泰卢固语", "tg": "塔吉克语", "th": "泰语",
    "tk": "土库曼语", "tl": "菲律宾语", "tr": "土耳其语", "tt": "鞑靼语",
    "uk": "乌克兰语", "ur": "乌尔都语", "uz": "乌兹别克语", "vi": "越南语",
    "yi": "意第绪语", "yo": "约鲁巴语", "zh": "中文", "yue": "粤语",
}

TARGET_LANGUAGES: tuple[str, ...] = ("zh", "en", "ja")
TARGET_NAMES_ZH = {"zh": "中文（简体）", "en": "English", "ja": "日本語"}
TARGET_NAMES_EN = {"zh": "Chinese (Simplified)", "en": "English", "ja": "Japanese"}
TARGET_PROMPT_NAMES = {
    "zh": "Simplified Chinese",
    "en": "English",
    "ja": "Japanese",
}


def normalize_language_code(code: str | None) -> str:
    value = (code or "").strip().lower().replace("_", "-")
    if value in ("", "auto", "detect"):
        return "auto"
    return value


def is_valid_language_code(code: str | None) -> bool:
    value = normalize_language_code(code)
    return value == "auto" or value in WHISPER_CODES


def language_name(code: str, english: bool = False, custom_name: str = "") -> str:
    value = normalize_language_code(code)
    if custom_name:
        return custom_name
    table = LANGUAGE_NAMES_EN if english else LANGUAGE_NAMES_ZH
    return table.get(value, value.upper() if len(value) <= 3 else value)


def language_name_for_prompt(code: str, custom_name: str = "") -> str:
    value = normalize_language_code(code)
    if custom_name:
        return custom_name
    return LANGUAGE_NAMES_EN.get(value, value)


def suffix_for_language(code: str) -> str:
    value = normalize_language_code(code)
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "", value).lower()
    return cleaned or "auto"


def target_display_name(code: str, language: str = "zh_CN") -> str:
    if language == "en_US":
        return TARGET_NAMES_EN.get(code, code)
    return TARGET_NAMES_ZH.get(code, code)


def target_prompt_name(code: str) -> str:
    return TARGET_PROMPT_NAMES.get(code, "Simplified Chinese")


def code_display(code: str, english: bool = False) -> str:
    name = language_name(code, english=english)
    if code == "auto":
        return "Auto detect" if english else "自动检测"
    return f"{name} ({code})" if code else name
