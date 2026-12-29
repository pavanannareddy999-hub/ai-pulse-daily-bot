"""Static lists: categories, publisher allowlists, feeds, texts. Imported into bot.py."""
import re

CATEGORIES = {"Models": "🧠", "Research": "🔬", "Robotics": "🦾", "Tools": "🛠", "Policy": "⚖️",
              "Funding": "💰", "Hardware": "🔌", "India": "🇮🇳", "Explainer": "📖", "Other": "📰"}
CAT_COLORS = {"Models": (124, 92, 255), "Research": (31, 182, 255), "Robotics": (255, 138, 61),
              "Tools": (46, 212, 122), "Policy": (255, 200, 61), "Funding": (242, 201, 76),
              "Hardware": (235, 87, 87), "India": (255, 153, 51), "Explainer": (236, 98, 170),
              "Other": (136, 146, 176)}

HN_QUERIES = ["AI", "LLM", "OpenAI", "Gemini", "Claude", "Anthropic", "robot", "model"]

# Only these publishers are ever used. PRIMARY = the company/lab itself. PRESS = reputable outlets.
PRIMARY_DOMAINS = {"openai.com", "blog.google", "deepmind.google", "huggingface.co", "anthropic.com",
                   "ai.meta.com", "microsoft.com", "nvidia.com", "aws.amazon.com", "mistral.ai",
                   "cohere.com", "stability.ai", "research.google"}
PRESS_DOMAINS = {"techcrunch.com", "theverge.com", "technologyreview.com", "arstechnica.com",
                 "wired.com", "venturebeat.com", "reuters.com", "nature.com", "science.org",
                 "inc42.com", "economictimes.indiatimes.com", "livemint.com", "thehindu.com",
                 "spectrum.ieee.org", "siliconangle.com", "engadget.com"}
BREAKING_DOMAINS = {"openai.com", "blog.google", "deepmind.google", "anthropic.com", "ai.meta.com", "mistral.ai"}

FEEDS = {
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google AI": "https://blog.google/technology/ai/rss/",
    "DeepMind": "https://deepmind.google/blog/rss.xml",
    "Hugging Face": "https://huggingface.co/blog/feed.xml",
        "NVIDIA": "https://blogs.nvidia.com/feed/",
    "AWS ML": "https://aws.amazon.com/blogs/machine-learning/feed/",
    "TechCrunch": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "The Verge": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "MIT Technology Review": "https://www.technologyreview.com/topic/artificial-intelligence/feed",
    "Ars Technica": "https://arstechnica.com/ai/feed/",
    "Wired": "https://www.wired.com/feed/tag/ai/latest/rss",
    "Google Research": "https://research.google/blog/rss/",
    "IEEE Spectrum": "https://spectrum.ieee.org/feeds/topic/artificial-intelligence.rss",
    "SiliconANGLE": "https://siliconangle.com/category/ai/feed/",
    "Engadget": "https://www.engadget.com/rss.xml",
    "Inc42": "https://inc42.com/feed/",
    "Mint": "https://www.livemint.com/rss/technology",
    "Economic Times": "https://economictimes.indiatimes.com/tech/rssfeeds/13357270.cms",
    "The Hindu": "https://www.thehindu.com/sci-tech/technology/feeder/default.rss",
}
GENERAL_FEEDS = {"NVIDIA", "Engadget", "Inc42", "Mint", "Economic Times", "The Hindu"}   # not AI-only: keyword filter applies
BREAKING_FEEDS = ["OpenAI", "Google AI", "DeepMind"]
# Sites without an RSS feed: (listing page, link regex, base url). Best effort; the weekly report flags dead ones.
PAGE_SOURCES = {
    "Anthropic": ("https://www.anthropic.com/news", r'href="((?:https://www\.anthropic\.com)?/news/[a-z0-9][a-z0-9\-]+)"', "https://www.anthropic.com"),
    "Meta AI": ("https://ai.meta.com/blog/", r'href="((?:https://ai\.meta\.com)?/blog/[a-z0-9][a-z0-9\-]+/?)"', "https://ai.meta.com"),
    "Mistral": ("https://mistral.ai/news", r'href="((?:https://mistral\.ai)?/news/[a-z0-9][a-z0-9\-]+)"', "https://mistral.ai"),
    "Cohere": ("https://cohere.com/blog", r'href="((?:https://cohere\.com)?/blog/[a-z0-9][a-z0-9\-]+)"', "https://cohere.com"),
}
BREAKING_PAGES = ["Anthropic", "Meta AI", "Mistral"]
AI_WORDS = re.compile(r"\b(ai|a\.i\.|artificial intelligence|llm|llms|gpt|gemini|claude|openai|anthropic|deepmind|"
                      r"machine learning|chatbot|generative|copilot|robot|robotics|neural|agentic|agents?)\b", re.I)
# Vendor tutorials and customer stories ("Build a ... with Amazon Bedrock", "How Zuora uses ..."): marketing, not news.
PROMO_TITLE = re.compile(r"^(?:build(?:ing)?|deploy(?:ing)?|creat(?:e|ing)|implement(?:ing)?|automat(?:e|ing)|"
                         r"optimi[sz](?:e|ing)|accelerat(?:e|ing)|set(?:ting)? up|get(?:ting)? started|"
                         r"(?:a )?(?:step-by-step|hands-on|guide|tutorial)|how to)\b|"
                         r"^how .{2,60}? (?:uses?|used|built|builds|scale[sd]?|improve[sd]?|reduce[sd]?|cuts?|"
                         r"achieve[sd]?|transform(?:s|ed)?|accelerate[sd]?|automate[sd]?|optimi[sz]e[sd]?)\b|"
                         r"\b(?:using|with|on|uses?) (?:amazon|aws) (?:bedrock|sagemaker|q|quick|nova|lambda|neptune|opensearch|trainium|inferentia)\b|\bcustomer stor(?:y|ies)\b", re.I)
PROMO_URL = re.compile(r"/customer-stor(?:y|ies)/", re.I)
COMPANY_DAY_LIMIT = {"Amazon": 1}      # stricter than MAX_PER_COMPANY: the AWS blog publishes many posts a day

STOPWORDS = set("the a an of to in on for and or with by at from is are new its it as this that how why what "
                "ai says said will can into over after more about launches launch releases release announces "
                "announced unveils introduces".split())

WHATSAPP_URL = "https://whatsapp.com/channel/0029VbAI1zcGzzKWGG2NeO24"      # "" removes the link everywhere
WHATSAPP_LINE = f'💬 <a href="{WHATSAPP_URL}">Follow on WhatsApp</a>' if WHATSAPP_URL else ""

DESCRIPTION = ("Daily AI news: 6-7 posts a day, each linked to its original source (AI labs and top tech press). "
               "Auto-curated with AI and fact-checked against the article.")
WELCOME = ("👋 <b>Welcome!</b>\n\n"
           "🤖 6-7 AI posts every day (news, a research paper in plain words, a tool of the day), "
           "a short recap around 10pm IST and a weekly roundup on Sundays.\n"
           "🔗 Every post links to the original source: AI labs' own announcements and trusted publishers only.\n"
           "✅ Posts are written by AI from the article itself and checked against it before publishing. "
           "Company claims are attributed, not presented as proven.\n"
           "🔕 Late-evening posts arrive silently.")


# Weekly "AI term explainer": (display name, English Wikipedia article title). Text comes only from that article.
TERMS = [("Large language model", "Large language model"), ("Transformer", "Transformer (deep learning architecture)"),
         ("Retrieval-augmented generation", "Retrieval-augmented generation"),
         ("Fine-tuning", "Fine-tuning (deep learning)"), ("RLHF", "Reinforcement learning from human feedback"),
         ("Prompt engineering", "Prompt engineering"), ("AI hallucination", "Hallucination (artificial intelligence)"),
         ("Diffusion model", "Diffusion model"), ("Neural network", "Neural network (machine learning)"),
         ("Generative adversarial network", "Generative adversarial network"), ("Word embedding", "Word embedding"),
         ("Overfitting", "Overfitting"), ("Gradient descent", "Gradient descent"),
         ("Backpropagation", "Backpropagation"), ("Convolutional neural network", "Convolutional neural network"),
         ("Attention mechanism", "Attention (machine learning)"), ("Knowledge distillation", "Knowledge distillation"),
         ("Mixture of experts", "Mixture of experts"), ("Artificial general intelligence", "Artificial general intelligence"),
         ("AI alignment", "AI alignment"), ("Computer vision", "Computer vision"),
         ("Natural language processing", "Natural language processing"), ("Reinforcement learning", "Reinforcement learning"),
         ("Supervised learning", "Supervised learning"), ("Unsupervised learning", "Unsupervised learning"),
         ("Self-supervised learning", "Self-supervised learning"), ("Transfer learning", "Transfer learning"),
         ("Federated learning", "Federated learning"), ("Neural scaling law", "Neural scaling law"),
         ("Deepfake", "Deepfake"), ("Turing test", "Turing test"), ("Vector database", "Vector database"),
         ("Synthetic data", "Synthetic data"), ("Intelligent agent", "Intelligent agent"),
         ("Multimodal learning", "Multimodal learning"), ("Speech recognition", "Speech recognition"),
         ("Machine translation", "Machine translation"), ("Recommender system", "Recommender system"),
         ("Explainable AI", "Explainable artificial intelligence")]
