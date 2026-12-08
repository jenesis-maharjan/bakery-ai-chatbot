# ==========================================
# SBERT INTENT ENGINE v2 - ENHANCED NLP
# Fixes: order parsing, CF integration, fuzzy matching, context awareness
# ==========================================

import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
import re
from typing import Dict, List, Tuple, Optional
import random
from menu_data import menu
from dataset import chat_dataset
from collaborative_filtering import CollaborativeFiltering
from difflib import get_close_matches


# ─── Canonical menu alias map ───────────────────────────────────────────────
# Maps every reasonable user phrase → normalized menu key
ITEM_ALIASES: Dict[str, str] = {
    # chocolate cake
    "chocolate cake": "chocolate_cake",
    "choco cake": "chocolate_cake",
    "choc cake": "chocolate_cake",
    "dark cake": "chocolate_cake",

    # vanilla cake
    "vanilla cake": "vanilla_cake",
    "plain cake": "vanilla_cake",
    "white cake": "vanilla_cake",

    # red velvet
    "red velvet cake": "red_velvet_cake",
    "red velvet": "red_velvet_cake",
    "velvet cake": "red_velvet_cake",

    # black forest
    "black forest cake": "black_forest_cake",
    "black forest": "black_forest_cake",
    "forest cake": "black_forest_cake",

    # generic "cake" → default to chocolate
    "cake": "chocolate_cake",

    # pastries
    "chocolate pastry": "chocolate_pastry",
    "choco pastry": "chocolate_pastry",
    "mango pastry": "mango_pastry",
    "strawberry pastry": "strawberry_pastry",
    "berry pastry": "strawberry_pastry",
    "pastry": "chocolate_pastry",
    "pastries": "chocolate_pastry",

    # croissants
    "butter croissant": "butter_croissant",
    "plain croissant": "butter_croissant",
    "croissant": "butter_croissant",
    "croissants": "butter_croissant",
    "chocolate croissant": "chocolate_croissant",
    "choco croissant": "chocolate_croissant",

    # other items
    "brownie": "brownie",
    "brownies": "brownie",
    "choco chip cookie": "choco_chip_cookie",
    "chocolate chip cookie": "choco_chip_cookie",
    "choco cookie": "choco_chip_cookie",
    "chocolate cookie": "choco_chip_cookie",
    "cookie": "choco_chip_cookie",
    "cookies": "choco_chip_cookie",
    "oatmeal cookie": "oatmeal_cookie",
    "oat cookie": "oatmeal_cookie",
    "oatmeal cookies": "oatmeal_cookie",
    "donut": "donut",
    "doughnut": "donut",
    "donuts": "donut",
    "cupcake": "cupcake",
    "cup cake": "cupcake",
    "cupcakes": "cupcake",
    "garlic bread": "garlic_bread",
    "garlic breads": "garlic_bread",
}

# Quantity word mapping
QUANTITY_WORDS = {
    'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
    'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
    'a': 1, 'an': 1, 'couple': 2, 'few': 3, 'half a dozen': 6,
    'dozen': 12,
}

# Discount constants (single source of truth)
DISCOUNT_RULES = {
    'pastry_items': ["chocolate_pastry", "mango_pastry", "strawberry_pastry"],
    'croissant_items': ["butter_croissant", "chocolate_croissant"],
    'pastry_buy3_get1_price': 150,
    'croissant_discount': 0.15,
    'order_above_50_discount': 0.10,
    'tier_discounts': {'Platinum': 0.15, 'Gold': 0.10, 'Silver': 0.05, 'Bronze': 0.0},
}


def calculate_discount(cart: list, tier: str = "Bronze") -> Tuple[float, float, float, str]:
    """Single source of truth for discount calculation.
    Returns (subtotal, discount, tax, discount_breakdown)."""
    subtotal = sum(item["qty"] * item["price"] for item in cart)
    discount = 0.0
    breakdown = ""

    # Tier discount
    tier_rate = DISCOUNT_RULES['tier_discounts'].get(tier, 0)
    if tier_rate > 0:
        td = subtotal * tier_rate
        discount += td
        breakdown += f"• {tier} tier ({int(tier_rate*100)}% off): -Rs.{td:.2f}\n"

    # Pastry: buy 3 get 1 free
    total_pastries = sum(item["qty"] for item in cart if item["item"] in DISCOUNT_RULES['pastry_items'])
    if total_pastries >= 3:
        free = total_pastries // 3
        pd = free * DISCOUNT_RULES['pastry_buy3_get1_price']
        discount += pd
        breakdown += f"• Buy 3 pastries get {free} free: -Rs.{pd:.2f}\n"

    # Croissant 15% off
    croissant_total = sum(item["qty"] * item["price"] for item in cart if item["item"] in DISCOUNT_RULES['croissant_items'])
    if croissant_total > 0:
        cd = croissant_total * DISCOUNT_RULES['croissant_discount']
        discount += cd
        breakdown += f"• 15% off croissants: -Rs.{cd:.2f}\n"

    # Order above Rs.50
    if subtotal > 50:
        od = subtotal * DISCOUNT_RULES['order_above_50_discount']
        discount += od
        breakdown += f"• 10% off (order > Rs.50): -Rs.{od:.2f}\n"

    discount = min(discount, subtotal)  # Can't discount more than subtotal
    tax = (subtotal - discount) * 0.08
    return subtotal, discount, tax, breakdown


def resolve_item(raw: str) -> Optional[str]:
    """Resolve a raw user string to a canonical menu key.
    Tries: exact alias → partial alias → fuzzy menu key match."""
    raw = raw.strip().lower()
    if not raw:
        return None

    # Direct alias
    if raw in ITEM_ALIASES:
        return ITEM_ALIASES[raw]

    # Direct menu key
    if raw in menu:
        return raw

    # Partial alias match (e.g. "choco" matches "chocolate_cake")
    for alias, key in ITEM_ALIASES.items():
        if raw in alias or alias in raw:
            return key

    # Partial menu key match (e.g. "velvet" → "red_velvet_cake")
    for key in menu:
        parts = key.replace("_", " ").split()
        if any(raw in part or part in raw for part in parts):
            return key

    # Fuzzy match on aliases + menu keys
    candidates = list(ITEM_ALIASES.keys()) + [k.replace("_", " ") for k in menu.keys()]
    matches = get_close_matches(raw, candidates, n=1, cutoff=0.6)
    if matches:
        m = matches[0]
        if m in ITEM_ALIASES:
            return ITEM_ALIASES[m]
        # reverse lookup menu key
        for k in menu:
            if k.replace("_", " ") == m:
                return k

    return None


def extract_order_items(text: str) -> List[Tuple[str, int]]:
    """
    Robust multi-strategy order extraction.
    Returns list of (menu_key, quantity) tuples.
    Strategies (priority order):
    1. "N <item>" or "<item> N"
    2. "N x <item>"
    3. Word quantities
    4. Update patterns ("make it N", "change to N")
    5. Bare item name (qty=1)
    """
    t = text.lower().strip()
    found: Dict[str, int] = {}

    def add(key, qty):
        if key and key in menu:
            found[key] = found.get(key, 0) + qty

    # Strategy 0: Update/change patterns – handle separately, qty replaces
    update_pattern = re.search(
        r'(?:make it|change to|update to|set to|change it to)\s+(\d+)\s*(.*)',
        t
    )
    if update_pattern:
        qty = int(update_pattern.group(1))
        raw_item = update_pattern.group(2).strip()
        key = resolve_item(raw_item) if raw_item else None
        return [(key, qty)] if key else []

    # Strategy 1: "N <item phrase>" – most common
    # Handles: "2 chocolate cake", "3 butter croissant", "1 oatmeal cookie"
    digit_first = re.finditer(r'(\d+)\s*(?:x\s*)?([a-z][a-z\s]{1,40}?)(?=\s*(?:and|,|\.|$|\d))', t)
    for m in digit_first:
        qty = int(m.group(1))
        raw = m.group(2).strip()
        key = resolve_item(raw)
        if key:
            add(key, qty)

    # Strategy 2: "<item phrase> N" – "chocolate cake 2"
    item_first = re.finditer(r'([a-z][a-z\s]{1,40}?)\s+(\d+)(?=\s|$)', t)
    for m in item_first:
        raw = m.group(1).strip()
        qty = int(m.group(2))
        key = resolve_item(raw)
        if key and key not in found:
            add(key, qty)

    # Strategy 3: Word quantities – "two chocolate cakes"
    qty_pattern = '|'.join(re.escape(w) for w in sorted(QUANTITY_WORDS, key=len, reverse=True))
    word_qty_re = re.finditer(rf'\b({qty_pattern})\s+([a-z][a-z\s]{{1,40}}?)(?=\s*(?:and|,|\.|$|\d))', t)
    for m in word_qty_re:
        qty = QUANTITY_WORDS[m.group(1)]
        raw = m.group(2).strip()
        key = resolve_item(raw)
        if key and key not in found:
            add(key, qty)

    # Strategy 4: Bare item name without quantity (qty=1)
    # Only if nothing was found yet or item not yet captured
    if not found:
        # Try longest-match alias first
        for alias in sorted(ITEM_ALIASES, key=len, reverse=True):
            if alias in t:
                key = ITEM_ALIASES[alias]
                if key not in found:
                    add(key, 1)

    # Final dedup pass – filter by actual menu presence
    return [(k, v) for k, v in found.items() if k in menu]


class SBERTIntentEngine:
    """
    Enhanced intent engine with:
    - Robust order parsing via extract_order_items()
    - Hybrid recommendation (CF + semantic + rule-based)
    - Context-aware responses
    - Unified discount calculations
    """

    def __init__(self):
        print("Loading Sentence-BERT model...")
        self.model = SentenceTransformer("all-MiniLM-L6-v2")
        self.last_intent = None
        self.last_confidence = 0.0
        # Optional: attached from app.py after both engines exist
        # (learning_engine.get_best_response_style() was defined but never
        # called anywhere — the Q-learning had no way to influence output).
        self.learning_engine = None

        self.product_descriptions = {
            "chocolate_cake": "rich decadent creamy sweet chocolatey moist fudgy birthday celebration",
            "vanilla_cake": "light fluffy sweet creamy buttery soft classic simple elegant",
            "red_velvet_cake": "velvety creamy rich tangy cocoa smooth elegant premium luxury",
            "black_forest_cake": "cherry chocolate creamy rich fruity decadent german forest",
            "chocolate_pastry": "creamy chocolatey soft sweet rich smooth quick snack bite",
            "mango_pastry": "fruity tropical sweet creamy refreshing tangy summer mango",
            "strawberry_pastry": "fruity sweet creamy fresh berry smooth pink strawberry",
            "butter_croissant": "flaky buttery crispy light airy golden french breakfast morning",
            "chocolate_croissant": "flaky chocolatey buttery crispy rich french breakfast morning",
            "brownie": "fudgy chocolatey dense rich gooey sweet square chewy",
            "choco_chip_cookie": "crispy chocolatey sweet buttery crunchy classic chips",
            "oatmeal_cookie": "healthy chewy sweet nutty wholesome oatmeal fiber",
            "donut": "soft sweet glazed fluffy fried sugary ring breakfast",
            "cupcake": "soft sweet creamy frosted fluffy colorful mini cake individual",
            "garlic_bread": "savory garlicky buttery crispy cheesy warm side dish bread",
        }

        # Rule-based cross-sell (fallback when CF has no data)
        self.rule_based_cross_sell = {
            "chocolate_cake": ["chocolate_pastry", "brownie", "choco_chip_cookie"],
            "vanilla_cake": ["cupcake", "donut", "butter_croissant"],
            "red_velvet_cake": ["strawberry_pastry", "cupcake", "brownie"],
            "black_forest_cake": ["chocolate_pastry", "mango_pastry", "donut"],
            "chocolate_pastry": ["chocolate_cake", "brownie", "choco_chip_cookie"],
            "mango_pastry": ["strawberry_pastry", "black_forest_cake", "donut"],
            "strawberry_pastry": ["mango_pastry", "red_velvet_cake", "cupcake"],
            "butter_croissant": ["chocolate_croissant", "oatmeal_cookie", "donut"],
            "chocolate_croissant": ["butter_croissant", "brownie", "chocolate_pastry"],
            "brownie": ["chocolate_cake", "chocolate_pastry", "choco_chip_cookie"],
            "choco_chip_cookie": ["brownie", "chocolate_pastry", "oatmeal_cookie"],
            "oatmeal_cookie": ["butter_croissant", "choco_chip_cookie", "donut"],
            "donut": ["cupcake", "chocolate_pastry", "butter_croissant"],
            "cupcake": ["donut", "brownie", "chocolate_pastry"],
            "garlic_bread": ["butter_croissant", "brownie", "oatmeal_cookie"],
        }

        # Initialize CF engine
        print("Loading Collaborative Filtering engine...")
        try:
            self.cf = CollaborativeFiltering()
            self.cf.build_similarity_matrix()
            if self.cf.has_data:
                print("✅ Collaborative Filtering Ready!")
            else:
                print("⚠️ CF: No purchase data yet – using rule-based recommendations")
        except Exception as e:
            print(f"⚠️ CF not available: {e}")
            self.cf = None

        self.intents = self._build_intents()

        # Build training corpus
        self.inputs, self.outputs, self.intent_labels = [], [], []
        for intent_name, intent_data in self.intents.items():
            for pattern in intent_data["patterns"]:
                self.inputs.append(pattern.lower())
                self.outputs.append(intent_data["response"])
                self.intent_labels.append(intent_name)

        print(f"Adding {len(chat_dataset)} dataset patterns...")
        for item in chat_dataset:
            self.inputs.append(item["input"].lower())
            self.outputs.append(item["output"])
            self.intent_labels.append(self._classify_dataset_intent(item["input"].lower()))

        print(f"Total training patterns: {len(self.inputs)}")
        print("Generating SBERT embeddings…")
        self.embeddings = self.model.encode(self.inputs, show_progress_bar=False)

        # Precompute product description embeddings ONCE.
        # (Previously re-encoded all 15 descriptions on every single
        # recommendation call inside get_recommendations() — a needless
        # per-request SBERT forward pass that added real latency.)
        self.product_desc_items = list(self.product_descriptions.keys())
        self.product_desc_embeddings = self.model.encode(
            list(self.product_descriptions.values()), show_progress_bar=False
        )
        print("✅ SBERT Engine Ready!")

    # ─── Intent builders ────────────────────────────────────────────────────

    def _classify_dataset_intent(self, text: str) -> str:
        if any(w in text for w in ["hi", "hello", "hey", "morning", "evening"]):
            return "greeting"
        if any(w in text for w in ["menu", "what do you have", "items"]):
            return "menu"
        if any(w in text for w in ["bill", "total", "price", "how much"]):
            return "bill"
        if any(w in text for w in ["cart", "my order", "added"]):
            return "cart"
        if any(w in text for w in ["deliver", "location", "address", "where is"]):
            return "location"
        if any(w in text for w in ["bye", "goodbye"]):
            return "goodbye"
        if any(w in text for w in ["thanks", "thank you"]):
            return "thanks"
        if any(w in text for w in ["discount", "offer", "deal"]):
            return "offers"
        if any(w in text for w in ["cake", "pastry", "croissant", "cookie", "donut", "brownie"]):
            return "order"
        return "general"

    def _build_intents(self) -> Dict:
        menu_lines = []
        for item, price in menu.items():
            desc = self.product_descriptions.get(item, "delicious")
            menu_lines.append(f"• {item.replace('_', ' ').title()}: Rs.{price}")
        menu_list = "\n".join(menu_lines)

        return {
            "greeting": {
                "patterns": [
                    "hello", "hi", "hey", "good morning", "good afternoon", "good evening",
                    "hi there", "hello there", "hey buddy", "what's up", "greetings",
                    "hi chatbot", "hello bot", "morning", "evening", "howdy", "namaste",
                    "yo", "is anyone there", "how are you doing", "good day",
                ],
                "response": "🍰 Welcome to our bakery! I'm your AI assistant.\n\nTry:\n• '2 chocolate cake' → add to cart\n• 'menu' → see all items\n• 'offers' → today's deals\n• 'recommend something sweet' → personalized picks",
            },
            "menu": {
                "patterns": [
                    "show menu", "menu", "what do you have", "items", "products",
                    "what can i order", "list items", "bakery items", "show all items",
                    "what's on the menu", "available items", "tell me menu", "display menu",
                    "show me the menu", "let me see the menu", "menu please", "list menu",
                    "give me menu", "what items are available", "what do you sell",
                    "show items", "what's available", "item list",
                ],
                "response": f"📋 **Our Menu:**\n\n{menu_list}\n\n💡 Order example: '2 chocolate cake'\n🎁 Type 'offers' to see today's deals!",
            },
            "location": {
                "patterns": [
                    "where are you", "location", "address", "shop location", "store address",
                    "where is the bakery", "how to reach", "directions", "near me",
                    "what is your address", "where are you located", "bakery address",
                    "visit shop", "physical store", "pickup location", "find you",
                    "where do i find you", "your location",
                ],
                "response": "📍 **Our Bakery Location**\n\n🏠 123 Bakery Street, Downtown\nKathmandu, Nepal 44600\n\n⏰ Mon–Fri: 8AM–10PM\n    Sat–Sun: 9AM–11PM\n\n📞 +977-1-555-BAKE\n🚗 Parking available behind building\n📌 Next to City Central Mall\n\nType 'delivery' for home delivery info!",
            },
            "recommendation": {
                "patterns": [
                    "recommend", "suggest", "what should i get", "what's good",
                    "something sweet", "something chocolate", "something fruity",
                    "i want something", "what do you suggest", "best seller",
                    "top rated", "customer favorite", "most popular", "signature item",
                    "what would you recommend", "any suggestions", "help me choose",
                    "what's your best", "tell me what to order", "surprise me",
                    "what's trending", "popular item", "i'm craving",
                ],
                "response": "dynamic_recommendation",
            },
            "cart": {
                "patterns": [
                    "cart", "my cart", "what's in my cart", "show cart",
                    "view cart", "current order", "items i ordered", "show my cart",
                    "what did i order", "list cart", "cart items", "show my order",
                    "view order", "my bag", "shopping cart", "what's in my bag",
                    "see cart", "check cart",
                ],
                "response": "dynamic_cart",
            },
            "bill": {
                "patterns": [
                    "bill", "total", "show bill", "my bill", "how much",
                    "total cost", "price total", "calculate total", "what's the total",
                    "show total", "get bill", "my total", "bill please", "invoice",
                    "show invoice", "my order total", "calculate bill", "how much total",
                ],
                "response": "dynamic_bill",
            },
            "remove_item": {
                "patterns": [
                    "remove", "delete", "take out", "cancel item", "remove from cart",
                    "don't want", "remove the", "delete the",
                ],
                "response": "dynamic_remove",
            },
            "help": {
                "patterns": [
                    "help", "how to use", "instructions", "guide", "what can you do",
                    "capabilities", "features", "how does this work", "need help",
                    "support", "assistance", "help me", "confused",
                ],
                "response": "🆘 **How to use Bakery Bot:**\n\n1️⃣ View Menu: 'menu'\n2️⃣ Order: '2 chocolate cake'\n3️⃣ Update qty: 'make it 3 chocolate cake'\n4️⃣ Remove: 'remove chocolate cake'\n5️⃣ Cart: 'cart'\n6️⃣ Bill: 'bill'\n7️⃣ Checkout: 'checkout'\n8️⃣ Recommend: 'recommend something sweet'\n9️⃣ Offers: 'offers'\n🔟 Location: 'location'",
            },
            "goodbye": {
                "patterns": [
                    "bye", "goodbye", "see you", "exit", "quit", "thanks bye",
                    "thank you bye", "later", "cya", "take care", "see you later",
                    "good night", "have a good day", "bye bye",
                ],
                "response": "👋 Thank you for visiting! Come back for fresh treats! 🍰",
            },
            "thanks": {
                "patterns": [
                    "thanks", "thank you", "appreciate it", "good bot", "you're helpful",
                    "nice bot", "great service", "awesome", "perfect", "excellent",
                    "cool", "nice", "great", "amazing", "wonderful",
                ],
                "response": "😊 Happy to help! Enjoy your treats! 🍰",
            },
            "checkout": {
                "patterns": [
                    "checkout", "pay", "complete order", "buy now", "place order",
                    "finalize order", "order now", "proceed to payment", "cash out",
                    "check out", "purchase now", "complete purchase", "i want to pay",
                    "ready to pay", "proceed", "finish order",
                ],
                "response": "dynamic_checkout",
            },
            "offers": {
                "patterns": [
                    "offers", "discount", "deal", "promotion", "special offer",
                    "sale", "any offers", "discount code", "coupon", "special deals",
                    "today's offers", "current offers", "best deals", "savings",
                    "cheap items", "discounts available", "any discount",
                ],
                "response": "🎉 **TODAY'S OFFERS:**\n\n🥐 Buy ANY 3 pastries → 1 FREE!\n🥐 15% OFF all croissants!\n💰 10% OFF orders above Rs.50!\n⭐ Loyalty tier bonuses (up to 15% off)!\n\n💡 Discounts apply automatically at checkout!",
            },
            "delivery": {
                "patterns": [
                    "delivery", "deliver", "shipping", "home delivery", "delivery time",
                    "delivery charge", "free delivery", "deliver to home", "door delivery",
                    "delivery info", "track order", "where is my order",
                    "fast delivery", "pickup available", "open now", "timing",
                ],
                "response": "🚚 **Delivery Info:**\n\n✅ Free delivery on orders above Rs.30\n⏰ 30–45 min estimated time\n💵 Cash on delivery available\n📅 Daily 8AM–10PM\n\n🏬 Pickup also available at our store!\nType 'location' for directions.",
            },
            "loyalty": {
                "patterns": [
                    "loyalty", "points", "my points", "reward", "tier", "membership",
                    "how many points", "loyalty program", "bronze silver gold platinum",
                    "my tier", "earning points",
                ],
                "response": "⭐ **Loyalty Program:**\n\n📦 Earn 1 point per order!\n\n🏆 Tiers:\n• Bronze (1–2 orders): No discount\n• Silver (3–4 orders): 5% off\n• Gold (5–9 orders): 10% off\n• Platinum (10+ orders): 15% off\n\n💡 Enter your email at checkout to track points!",
            },
            "general": {
                "patterns": ["what now", "idk", "nothing", "blah blah"],
                "response": "🎯 Ask me anything about our bakery!\n• 'menu' – all items\n• '2 chocolate cake' – order\n• 'location' – find us\n• 'recommend' – personalized picks",
            },
        }

    # ─── Core response method ────────────────────────────────────────────────

    def get_response(self, user_input: str, bakery_instance=None) -> str:
        """Main response dispatcher."""
        t = user_input.lower().strip()
        self.last_intent = "general"
        self.last_confidence = 0.5

        # ── 1. Remove-item intent (check before order extraction) ──────────
        remove_kws = ["remove", "delete", "take out", "cancel", "don't want", "no more"]
        if any(kw in t for kw in remove_kws) and bakery_instance:
            return self._handle_remove(t, bakery_instance)

        # ── 2. Order extraction (highest priority after remove) ───────────
        order_items = extract_order_items(t)
        if order_items and bakery_instance:
            self.last_intent = "order"
            self.last_confidence = 0.95
            return self._handle_order(order_items, t, bakery_instance)

        # ── 3. Hard-keyword shortcuts (fast path) ─────────────────────────
        if any(kw in t for kw in ["location", "address", "where are you", "directions", "near me"]):
            self.last_intent = "location"
            self.last_confidence = 0.99
            return self.intents["location"]["response"]

        if any(kw in t for kw in ["recommend", "suggest", "craving", "something sweet",
                                    "something chocolate", "something fruity", "surprise me",
                                    "what should i", "what's good"]):
            self.last_intent = "recommendation"
            self.last_confidence = 0.99
            return self.get_recommendations(t, bakery_instance)

        # ── 4. SBERT semantic matching ─────────────────────────────────────
        user_emb = self.model.encode([t])
        scores = cosine_similarity(user_emb, self.embeddings)[0]
        best_idx = int(np.argmax(scores))
        best_score = float(scores[best_idx])

        self.last_confidence = best_score
        self.last_intent = self.intent_labels[best_idx] if best_idx < len(self.intent_labels) else "general"
        response = self.outputs[best_idx] if best_idx < len(self.outputs) else ""

        # ── 5. Dynamic responses ──────────────────────────────────────────
        if response == "dynamic_cart":
            return self._get_cart_response(bakery_instance)
        if response == "dynamic_bill":
            return self._get_bill_response(bakery_instance)
        if response == "dynamic_checkout":
            return self._get_checkout_response(bakery_instance)
        if response == "dynamic_recommendation":
            return self.get_recommendations(t, bakery_instance)
        if response == "dynamic_remove":
            return self._handle_remove(t, bakery_instance)

        # ── 6. Low-confidence fallback ────────────────────────────────────
        if best_score < 0.38:
            # Try to detect if user is asking about an item
            for alias in sorted(ITEM_ALIASES, key=len, reverse=True):
                if alias in t:
                    key = ITEM_ALIASES[alias]
                    return f"🍰 Did you want to order **{key.replace('_', ' ').title()}** (Rs.{menu[key]})?\nJust say something like: '2 {key.replace('_', ' ')}'"

            # Use the Q-learning engine's learned style (concise/detailed/
            # friendly) to pick which fallback copy to show. This is the
            # one place get_best_response_style() actually gets consulted —
            # previously it was computed by learning_engine.py but never
            # called from anywhere, so the RL loop had no observable effect.
            style = "friendly"
            if self.learning_engine:
                try:
                    style = self.learning_engine.get_best_response_style(t, "general", best_score)
                except Exception:
                    pass

            if style == "concise":
                return "🤔 Not sure what you meant. Try 'menu' or '2 chocolate cake'."
            if style == "detailed":
                return ("🤔 I didn't quite catch that. Here's what I can help with:\n"
                        "• 'menu' – see all items with prices\n"
                        "• '2 chocolate cake' – place an order (any quantity/item combo works)\n"
                        "• 'cart' – view your current order and running total\n"
                        "• 'bill' – see subtotal, discounts, and tax\n"
                        "• 'recommend something sweet' – get personalized picks\n"
                        "• 'checkout' – finalize your order")
            return ("🤔 I didn't quite catch that. Try:\n"
                    "• 'menu' – see all items\n"
                    "• '2 chocolate cake' – place order\n"
                    "• 'cart' – view cart\n"
                    "• 'recommend something sweet' – get suggestions")

        return response

    # ─── Order handler ───────────────────────────────────────────────────────

    def _handle_order(self, order_items: List[Tuple[str, int]], raw_input: str, bakery) -> str:
        """Process extracted order items and update cart."""
        # BUG FIX: the old check only matched the literal phrase "make it"
        # (e.g. "make it 3 croissant"). But extract_order_items() ALSO
        # successfully parses "make croissant 3", "update croissant to 3",
        # "set croissant to 3" as (butter_croissant, 3) via Strategy 2 —
        # those just never set is_update=True, so an existing cart item got
        # qty ADDED to (2 + 3 = 5) instead of REPLACED (= 3), even though
        # the user was clearly asking to set the quantity, not add more.
        is_update = (
            any(kw in raw_input for kw in
                ["make it", "change to", "update to", "set to", "actually", "instead"])
            or (
                re.match(r'^\s*(make|update|set|change)\b', raw_input) is not None
                and "more" not in raw_input
                and "add" not in raw_input
            )
        )
        responses = []
        added_keys = []

        for key, qty in order_items:
            existing = next((ci for ci in bakery.cart if ci["item"] == key), None)
            name = key.replace("_", " ").title()
            price = menu[key]

            if existing:
                if is_update:
                    old = existing["qty"]
                    existing["qty"] = qty
                    responses.append(f"🔄 Updated {name}: {old} → {qty} (Rs.{qty * price})")
                else:
                    existing["qty"] += qty
                    responses.append(f"✅ Added {qty} more {name}! Now have {existing['qty']} (Rs.{existing['qty'] * price})")
            else:
                bakery.cart.append({"item": key, "qty": qty, "price": price})
                responses.append(f"✅ {qty} × {name} added to cart! (Rs.{qty * price})")
            added_keys.append(key)

        result = "\n".join(responses)

        # Cross-sell recommendations
        cross = self._get_cross_sell(added_keys, bakery.cart)
        if cross:
            result += cross

        # Pastry offer nudge
        pastry_count = sum(ci["qty"] for ci in bakery.cart if ci["item"] in DISCOUNT_RULES['pastry_items'])
        if 1 <= pastry_count < 3:
            result += f"\n\n💡 Add {3 - pastry_count} more pastry/pastries → get 1 FREE!"
        elif pastry_count >= 3:
            result += f"\n\n🎁 You qualify for {pastry_count // 3} FREE pastry! Type 'cart' to see discount."

        result += "\n\n🛒 Type 'cart' to review | 'checkout' to order"
        return result

    # ─── Remove handler ──────────────────────────────────────────────────────

    def _handle_remove(self, text: str, bakery) -> str:
        """Remove an item from cart based on natural language."""
        if not bakery or not bakery.cart:
            return "🛒 Your cart is already empty!"

        # Find which item to remove
        for alias in sorted(ITEM_ALIASES, key=len, reverse=True):
            if alias in text:
                key = ITEM_ALIASES[alias]
                for i, ci in enumerate(bakery.cart):
                    if ci["item"] == key:
                        removed = bakery.cart.pop(i)
                        name = removed["item"].replace("_", " ").title()
                        return f"🗑️ Removed {removed['qty']} × {name} from cart.\n\nType 'cart' to review your order."
                return f"❌ {key.replace('_', ' ').title()} is not in your cart."

        # Try SBERT to find closest match in cart
        cart_names = [ci["item"].replace("_", " ") for ci in bakery.cart]
        matches = get_close_matches(text, cart_names, n=1, cutoff=0.4)
        if matches:
            for i, ci in enumerate(bakery.cart):
                if ci["item"].replace("_", " ") == matches[0]:
                    removed = bakery.cart.pop(i)
                    name = removed["item"].replace("_", " ").title()
                    return f"🗑️ Removed {removed['qty']} × {name} from cart."

        items_list = ", ".join(ci["item"].replace("_", " ").title() for ci in bakery.cart)
        return f"❓ Which item to remove? Your cart has: {items_list}\nExample: 'remove chocolate cake'"

    # ─── Cart / Bill / Checkout responses ────────────────────────────────────

    def _get_cart_response(self, bakery) -> str:
        if not bakery or not bakery.cart:
            return "🛒 Your cart is empty!\n\nType 'menu' to see our items. 🍰"

        subtotal, discount, tax, breakdown = calculate_discount(bakery.cart, bakery.customer_tier)
        total = subtotal - discount + tax

        msg = "🛒 **YOUR CART**\n━━━━━━━━━━━━━━━━━━━━━\n\n"
        for ci in bakery.cart:
            it = ci["qty"] * ci["price"]
            msg += f"🍰 {ci['item'].replace('_', ' ').title()}\n"
            msg += f"   {ci['qty']} × Rs.{ci['price']} = **Rs.{it}**\n\n"
        msg += "━━━━━━━━━━━━━━━━━━━━━\n"
        msg += f"Subtotal: Rs.{subtotal:.2f}\n"
        if discount > 0:
            msg += f"🎁 Discounts:\n{breakdown}Total saved: Rs.{discount:.2f}\n"
        msg += f"Tax (8%): Rs.{tax:.2f}\n"
        msg += f"**💎 TOTAL: Rs.{total:.2f}**\n\n"
        msg += "━━━━━━━━━━━━━━━━━━━━━\n"
        msg += "💡 Type 'checkout' to place your order!"
        return msg

    def _get_bill_response(self, bakery) -> str:
        if not bakery or not bakery.cart:
            return "💰 Cart is empty. Add items first! Type 'menu' 🍰"

        subtotal, discount, tax, breakdown = calculate_discount(bakery.cart, bakery.customer_tier)
        total = subtotal - discount + tax

        msg = "💰 **YOUR BILL**\n━━━━━━━━━━━━━━━━━━━━━\n\n"
        for ci in bakery.cart:
            it = ci["qty"] * ci["price"]
            msg += f"  • {ci['item'].replace('_', ' ').title()}: {ci['qty']} × Rs.{ci['price']} = Rs.{it}\n"
        msg += f"\n━━━━━━━━━━━━━━━━━━━━━\n"
        msg += f"Subtotal: Rs.{subtotal:.2f}\n"
        if discount > 0:
            msg += f"Discounts:\n{breakdown}"
        msg += f"Tax (8%): Rs.{tax:.2f}\n"
        msg += f"**GRAND TOTAL: Rs.{total:.2f}**\n\n"
        if bakery.loyalty_points > 0:
            msg += f"⭐ Your loyalty points: {bakery.loyalty_points} ({bakery.customer_tier} tier)\n"
        msg += "\n💡 Type 'checkout' to complete your purchase!"
        return msg

    def _get_checkout_response(self, bakery) -> str:
        if not bakery or not bakery.cart:
            return "🛒 Your cart is empty! Add items before checking out.\n\nType 'menu' to start."
        subtotal, discount, tax, _ = calculate_discount(bakery.cart, bakery.customer_tier)
        total = subtotal - discount + tax
        return (f"🎉 **Ready to Checkout!**\n\n"
                f"Order Total: **Rs.{total:.2f}**\n"
                f"(Rs.{discount:.2f} saved in discounts!)\n\n"
                f"A checkout form will appear — fill in your details to confirm your order. 📋")

    # ─── Recommendations ─────────────────────────────────────────────────────

    def get_recommendations(self, query: str, bakery=None) -> str:
        q = query.lower()
        cart_items = [ci["item"] for ci in bakery.cart] if bakery else []

        # 1. CF-based if cart has items and CF has data
        if cart_items and self.cf and self.cf.has_data:
            cf_recs = self.cf.get_collaborative_recommendations(cart_items, limit=4)
            if cf_recs:
                msg = "🤖 **Customers who bought your items also loved:**\n\n"
                for item, _, conf in cf_recs[:3]:
                    if item in menu:
                        msg += f"🍰 **{item.replace('_', ' ').title()}** – Rs.{menu[item]}\n"
                        msg += f"   {conf}% of customers also bought this\n\n"
                msg += "💡 Type 'qty item' to add, e.g. '1 brownie'"
                return msg

        # 2. Keyword cravings
        cravings = {
            "chocolate": ["chocolate_cake", "chocolate_pastry", "brownie", "choco_chip_cookie", "chocolate_croissant"],
            "fruit": ["mango_pastry", "strawberry_pastry", "black_forest_cake"],
            "sweet": ["chocolate_cake", "vanilla_cake", "cupcake", "donut", "chocolate_pastry"],
            "creamy": ["chocolate_cake", "vanilla_cake", "red_velvet_cake", "cupcake"],
            "flaky": ["butter_croissant", "chocolate_croissant"],
            "crispy": ["choco_chip_cookie", "oatmeal_cookie", "butter_croissant"],
            "soft": ["donut", "cupcake", "brownie"],
            "savory": ["garlic_bread"],
            "birthday": ["chocolate_cake", "red_velvet_cake", "black_forest_cake", "cupcake"],
            "breakfast": ["butter_croissant", "chocolate_croissant", "donut", "oatmeal_cookie"],
            "healthy": ["oatmeal_cookie", "garlic_bread"],
            "mango": ["mango_pastry"],
            "strawberry": ["strawberry_pastry"],
        }

        picked = []
        for craving, items in cravings.items():
            if craving in q:
                picked = [i for i in items if i not in cart_items][:5]
                break

        # 3. Semantic similarity fallback (uses precomputed embeddings —
        # one encode() call for the query, zero encode() calls for products)
        if not picked:
            q_emb = self.model.encode([q])
            sims = cosine_similarity(q_emb, self.product_desc_embeddings)[0]
            scores = list(zip(self.product_desc_items, sims))
            scores.sort(key=lambda x: x[1], reverse=True)
            picked = [i for i, s in scores[:5] if s > 0.2 and i not in cart_items]

        if not picked:
            picked = list(menu.keys())[:5]

        msg = "🔮 **Recommended for you:**\n\n"
        for item in picked[:4]:
            price = menu.get(item, 0)
            desc = self.product_descriptions.get(item, "delicious")
            msg += f"🍰 **{item.replace('_', ' ').title()}** – Rs.{price}\n"
            msg += f"   ✨ {desc[:50]}…\n\n"
        msg += f"💡 Order example: `2 {picked[0].replace('_', ' ')}`"
        return msg

    # ─── Cross-sell ──────────────────────────────────────────────────────────

    def _get_cross_sell(self, added_keys: List[str], cart: list) -> str:
        cart_keys = [ci["item"] for ci in cart]
        recs = []

        # CF first
        if self.cf and self.cf.has_data:
            cf_recs = self.cf.get_collaborative_recommendations(cart_keys, limit=3)
            for item, _, conf in cf_recs:
                if item in menu and item not in cart_keys:
                    recs.append((item, f"{conf}% also bought"))

        # Rule-based fallback
        if len(recs) < 2:
            for key in added_keys:
                for rec in self.rule_based_cross_sell.get(key, []):
                    if rec in menu and rec not in cart_keys and not any(r[0] == rec for r in recs):
                        recs.append((rec, "perfect pairing"))

        if not recs:
            return ""

        msg = "\n\n💡 **You might also like:**\n"
        for item, reason in recs[:2]:
            msg += f"   • {item.replace('_', ' ').title()} – Rs.{menu[item]} _{reason}_\n"
        return msg

    # ─── Compat / debug ──────────────────────────────────────────────────────

    def get_response_with_learning(self, user_input, bakery_instance=None,
                                   learning_engine=None, session_id=None, context=None):
        response = self.get_response(user_input, bakery_instance)
        if learning_engine and session_id:
            try:
                learning_engine.log_interaction_outcome(
                    session_id=session_id, user_message=user_input,
                    bot_response=response, intent=self.last_intent or "unknown",
                    confidence=self.last_confidence or 0.5,
                    user_completed_order=False,
                )
            except Exception:
                pass
        return response

    def get_cross_sell_recommendations(self, items_in_cart: List[str]) -> str:
        """Legacy compat wrapper."""
        return self._get_cross_sell(items_in_cart, [{"item": i, "qty": 1, "price": menu.get(i, 0)} for i in items_in_cart])

    def debug(self, user_input: str):
        emb = self.model.encode([user_input.lower()])
        scores = cosine_similarity(emb, self.embeddings)[0]
        top = scores.argsort()[-5:][::-1]
        print(f"\n{'='*50}\nDebug: '{user_input}'\n{'='*50}")
        for i in top:
            if i < len(self.inputs):
                print(f"Pattern: {self.inputs[i]}")
                print(f"Intent: {self.intent_labels[i]} | Score: {scores[i]:.3f}\n{'-'*40}")