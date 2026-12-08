# ==========================================
# BAKERY BUSINESS LOGIC v2
# Fixes: discount duplication, unified calculation, edge cases
# ==========================================

from menu_data import menu
from datetime import datetime
import database
import uuid


# Import shared discount logic (avoids the 3-file duplication bug)
try:
    from sbert_engine import calculate_discount, DISCOUNT_RULES
except ImportError:
    # Fallback if imported before sbert_engine
    def calculate_discount(cart, tier="Bronze"):
        subtotal = sum(i["qty"] * i["price"] for i in cart)
        discount = 0.0
        tier_rates = {'Platinum': 0.15, 'Gold': 0.10, 'Silver': 0.05, 'Bronze': 0.0}
        discount += subtotal * tier_rates.get(tier, 0)
        pastries = ["chocolate_pastry", "mango_pastry", "strawberry_pastry"]
        total_p = sum(i["qty"] for i in cart if i["item"] in pastries)
        if total_p >= 3:
            discount += (total_p // 3) * 150
        croissants = ["butter_croissant", "chocolate_croissant"]
        ct = sum(i["qty"] * i["price"] for i in cart if i["item"] in croissants)
        if ct > 0:
            discount += ct * 0.15
        if subtotal > 50:
            discount += subtotal * 0.10
        discount = min(discount, subtotal)
        tax = (subtotal - discount) * 0.08
        return subtotal, discount, tax, ""


class Bakery:
    """Bakery session: cart management, order saving, loyalty."""

    def __init__(self, session_id=None):
        self.session_id = session_id or str(uuid.uuid4())
        self.cart = []
        self.loyalty_points = 0
        self.customer_tier = "Bronze"
        self.customer_email = None

    # ─── Cart operations ─────────────────────────────────────────────────────

    def add_to_cart(self, item: str, qty: int) -> str:
        key = item.lower().replace(" ", "_")
        if key not in menu:
            from difflib import get_close_matches
            close = get_close_matches(key, menu.keys(), n=3, cutoff=0.6)
            if close:
                return (f"❌ '{item}' not found. Did you mean: "
                        f"{', '.join(m.replace('_', ' ') for m in close)}?")
            return f"❌ '{item}' is not on our menu. Type 'menu' to see available items."

        for ci in self.cart:
            if ci["item"] == key:
                ci["qty"] += qty
                return (f"✅ Added {qty} more {key.replace('_', ' ').title()}! "
                        f"Now have {ci['qty']} (Rs.{ci['qty'] * ci['price']})")

        self.cart.append({"item": key, "qty": qty, "price": menu[key]})
        return f"✅ {qty} × {key.replace('_', ' ').title()} added! (Rs.{qty * menu[key]})"

    def remove_item(self, item: str) -> str:
        key = item.lower().replace(" ", "_")
        for i, ci in enumerate(self.cart):
            if ci["item"] == key:
                removed = self.cart.pop(i)
                return f"🗑️ Removed {removed['qty']} × {removed['item'].replace('_', ' ').title()} from cart."
        return f"❌ '{item}' not found in your cart."

    def get_total(self) -> float:
        return sum(ci["qty"] * ci["price"] for ci in self.cart)

    def get_cart_summary(self) -> str:
        """HTML summary for sidebar."""
        return "".join(
            f"• {ci['qty']} × {ci['item'].replace('_', ' ').title()} = Rs.{ci['qty'] * ci['price']}<br>"
            for ci in self.cart
        )

    # ─── Bill / Checkout ─────────────────────────────────────────────────────

    def get_bill(self) -> str:
        if not self.cart:
            return "🛒 Your cart is empty. Add items first! Type 'menu'"

        subtotal, discount, tax, breakdown = calculate_discount(self.cart, self.customer_tier)
        total = subtotal - discount + tax

        bill = "🧾 **Your Bill:**\n\n"
        for ci in self.cart:
            bill += f"  {ci['qty']} × {ci['item'].replace('_', ' ').title()} = Rs.{ci['qty'] * ci['price']}\n"
        bill += f"\nSubtotal: Rs.{subtotal:.2f}\n"
        if discount > 0:
            bill += f"Discounts:\n{breakdown}Total saved: Rs.{discount:.2f}\n"
        bill += f"Tax (8%): Rs.{tax:.2f}\n"
        bill += f"**TOTAL: Rs.{total:.2f}**\n\n"
        if self.loyalty_points:
            bill += f"⭐ Points: {self.loyalty_points} | Tier: {self.customer_tier}\n"
        bill += "\nType 'checkout' to place your order!"
        return bill

    def initiate_checkout(self) -> str:
        if not self.cart:
            return "Your cart is empty. Add items before checkout!"

        subtotal, discount, tax, breakdown = calculate_discount(self.cart, self.customer_tier)
        total = subtotal - discount + tax

        return (f"🎉 Ready to Checkout!\n\n"
                f"Subtotal: Rs.{subtotal:.2f}\n"
                f"Discounts: -Rs.{discount:.2f}\n"
                f"Tax (8%): Rs.{tax:.2f}\n"
                f"Total: Rs.{total:.2f}\n\n"
                f"Loyalty: {self.loyalty_points} pts | {self.customer_tier} tier\n\n"
                f"Fill in the checkout form to complete your order!")

    # ─── Save order ──────────────────────────────────────────────────────────

    def save_order(self, name: str, email: str = "", phone: str = "", address: str = "") -> str:
        try:
            if not self.cart:
                return "❌ Cart is empty – nothing to save."

            conn = database.connect()
            cursor = conn.cursor()

            subtotal, discount, tax, breakdown = calculate_discount(self.cart, self.customer_tier)
            total = round(subtotal - discount + tax, 2)
            date = datetime.now()
            points_earned = 1  # 1 point per order

            # Upsert customer
            cursor.execute(
                "SELECT id, loyalty_points, total_orders, total_spent, current_tier "
                "FROM customers WHERE email = %s",
                (email,)
            )
            existing = cursor.fetchone()

            if existing:
                cid, cur_pts, tot_orders, cur_spent, _ = existing
                cur_pts = int(cur_pts or 0)
                tot_orders = int(tot_orders or 0) + 1
                cur_spent = float(cur_spent or 0) + total
                new_pts = cur_pts + points_earned
                new_tier = self._tier_for(tot_orders)

                cursor.execute(
                    "UPDATE customers SET loyalty_points=%s, total_orders=%s, "
                    "total_spent=%s, current_tier=%s, last_order_date=%s WHERE id=%s",
                    (new_pts, tot_orders, cur_spent, new_tier, date, cid)
                )
                self.loyalty_points = new_pts
                self.customer_tier = new_tier
                tier_msg = f"\n📦 Order #{tot_orders} complete! (+{points_earned} point)"
            else:
                new_tier = "Bronze"
                cursor.execute(
                    "INSERT INTO customers (email,phone,name,loyalty_points,total_orders,"
                    "total_spent,current_tier,last_order_date) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (email, phone, name, points_earned, 1, total, new_tier, date)
                )
                self.loyalty_points = points_earned
                self.customer_tier = new_tier
                tier_msg = f"\n🎉 Welcome! Earned {points_earned} loyalty point!"

            # Insert order
            cursor.execute(
                "INSERT INTO orders (customer_name,total,date,address,phone,email,"
                "session_id,loyalty_points_earned,order_status) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (name, total, date, address, phone, email,
                 self.session_id, points_earned, 'pending')
            )
            order_id = cursor.lastrowid

            # Insert order items
            for ci in self.cart:
                cursor.execute(
                    "INSERT INTO order_items (order_id,item_name,quantity,price) VALUES (%s,%s,%s,%s)",
                    (order_id, ci["item"], ci["qty"], ci["price"])
                )

            conn.commit()
            conn.close()

            self.cart = []
            self.customer_email = email

            # Next tier progress
            next_msg = self._next_tier_message()

            return (f"✅ Order Placed Successfully!\n\n"
                    f"Order ID: #{order_id}\n"
                    f"Customer: {name}\n"
                    f"Email: {email}\n"
                    f"Delivery: {address}\n"
                    f"Phone: {phone}\n"
                    f"Total: Rs.{total:.2f}\n"
                    f"{tier_msg}\n\n"
                    f"⭐ Total Points: {self.loyalty_points} | {self.customer_tier}"
                    f"{next_msg}\n\n"
                    f"📱 Confirmation sent to {email}\n"
                    f"🚚 Estimated delivery: 30–45 min\n\n"
                    f"Thank you for choosing us! 🍰")

        except Exception as e:
            return f"❌ Error saving order: {str(e)}"

    @staticmethod
    def _tier_for(total_orders: int) -> str:
        if total_orders >= 10:
            return "Platinum"
        if total_orders >= 5:
            return "Gold"
        if total_orders >= 3:
            return "Silver"
        return "Bronze"

    def _next_tier_message(self) -> str:
        p = self.loyalty_points
        if self.customer_tier == "Bronze" and p < 3:
            return f"\n📈 {3 - p} more order(s) → Silver (5% off)"
        if self.customer_tier == "Silver" and p < 5:
            return f"\n📈 {5 - p} more order(s) → Gold (10% off)"
        if self.customer_tier == "Gold" and p < 10:
            return f"\n📈 {10 - p} more order(s) → Platinum (15% off)"
        if self.customer_tier == "Platinum":
            return "\n👑 You're at the top! Enjoy 15% off every order!"
        return ""