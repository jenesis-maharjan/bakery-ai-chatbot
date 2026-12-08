# ==========================================
# SMART LEARNING ENGINE - Q-LEARNING
# Learning from Orders, Ratings & Corrections
# ==========================================

from datetime import datetime, timedelta
from collections import defaultdict
import hashlib


class SmartLearningEngine:
    """
    Tabular Q-Learning engine for the bakery chatbot.

    The agent learns from:
        1. Completed orders
        2. Customer feedback ratings
        3. Chatbot intent corrections

    Q-learning learns:  State -> Action -> Reward -> Q-value

    Example:
        short_order_high      -> friendly -> +10
        short_order_high      -> concise  -> +5
        medium_unknown_low    -> detailed -> -5
    """

    # ---------------- INITIALIZATION ----------------

    def __init__(self, db_connection):
        self.db = db_connection
        self.q_table = defaultdict(lambda: defaultdict(float))
        self.learning_rate = 0.10
        self.discount_factor = 0.90
        self.actions = ["concise", "detailed", "friendly"]

        self._load_learned_patterns()
        self._load_q_values()

    # ---------------- DATABASE SETUP ----------------

    def _load_learned_patterns(self):
        """Make sure required learning tables exist."""
        try:
            cursor = self.db.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS learned_patterns (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    query_hash CHAR(32) NOT NULL,
                    user_query TEXT,
                    detected_intent VARCHAR(50),
                    confidence FLOAT,
                    was_correct BOOLEAN,
                    corrected_intent VARCHAR(50),
                    times_encountered INT DEFAULT 1,
                    last_seen DATETIME,
                    UNIQUE KEY uq_query_hash (query_hash),
                    INDEX idx_confidence (confidence)
                )
            """)
            self.db.commit()
            cursor.close()

            cursor = self.db.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS reward_log (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    session_id VARCHAR(100),
                    state_repr VARCHAR(120),
                    action VARCHAR(50),
                    reward FLOAT,
                    q_value FLOAT,
                    source VARCHAR(50),
                    created_at DATETIME,
                    INDEX idx_created (created_at),
                    INDEX idx_source (source)
                )
            """)
            self.db.commit()
            cursor.close()

        except Exception as e:
            print(f"[Q-LEARNING] Database initialization error: {e}")

    # ---------------- LOAD PREVIOUS Q VALUES ----------------

    def _load_q_values(self):
        """
        Reconstruct the Q-table from reward_log.
        Restores the latest learned values when the server restarts.
        """
        try:
            cursor = self.db.cursor(dictionary=True)
            cursor.execute("""
                SELECT state_repr, action, q_value
                FROM reward_log
                WHERE id IN (
                    SELECT MAX(id) FROM reward_log
                    GROUP BY state_repr, action
                )
            """)
            rows = cursor.fetchall()
            cursor.close()  

            for row in rows:
                self.q_table[row["state_repr"]][row["action"]] = float(row["q_value"] or 0)

            print(f"[Q-LEARNING] Loaded {len(rows)} Q-values from database.")

        except Exception as e:
            print(f"[Q-LEARNING] Could not load Q-values: {e}")

    # ---------------- STATE REPRESENTATION ----------------

    def _get_state(self, user_message: str, intent: str, confidence: float) -> str:
        """
        Convert the current chatbot situation into a state.
        Example: short_order_high, medium_recommendation_high, long_unknown_low
        """
        message_length = len(user_message.strip())

        if message_length < 10:
            msg_len = "short"
        elif message_length < 30:
            msg_len = "medium"
        else:
            msg_len = "long"

        if confidence >= 0.70:
            conf_level = "high"
        elif confidence >= 0.40:
            conf_level = "medium"
        else:
            conf_level = "low"

        intent = intent.lower().strip()
        return f"{msg_len}_{intent}_{conf_level}"

    # ---------------- Q-LEARNING UPDATE ----------------

    def _update_q_value(self, state: str, action: str, reward: float) -> float:
        """
        Standard Q-learning update:
        Q(s,a) = Q(s,a) + alpha * (reward + gamma * max(Q(s,a')) - Q(s,a))
        """
        current_q = self.q_table[state][action]
        max_next_q = max(self.q_table[state].values(), default=0)

        new_q = current_q + self.learning_rate * (
            reward + self.discount_factor * max_next_q - current_q
        )
        self.q_table[state][action] = new_q
        return round(new_q, 4)

    # ---------------- CHOOSE BEST ACTION ----------------

    def get_best_response_style(self, user_message: str, intent: str, confidence: float) -> str:
        """
        Choose the response style with the highest Q-value.
        If all actions have never been used, friendly is used as the initial default.
        """
        state = self._get_state(user_message, intent, confidence)

        for action in self.actions:
            self.q_table[state][action]  # ensure all actions exist in the Q-table

        return max(self.actions, key=lambda a: self.q_table[state].get(a, 0))

    # ---------------- SAVE REWARD EVENT ----------------

    def _save_reward(self, session_id, state, action, reward, q_value, source):
        """Save individual learning event to reward_log."""
        try:
            cursor = self.db.cursor()
            cursor.execute("""
                INSERT INTO reward_log
                (session_id, state_repr, action, reward, q_value, source, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (session_id, state, action, reward, q_value, source, datetime.now()))
            self.db.commit()
            cursor.close()

        except Exception as e:
            print(f"[Q-LEARNING] Reward logging error: {e}")

    # ---------------- LOG NORMAL CHAT INTERACTION ----------------

    def log_interaction_outcome(
        self, session_id: str, user_message: str, bot_response: str,
        intent: str, confidence: float, user_completed_order: bool,
        source: str = "chat", response_style: str = None
    ):
        """
        Record a chatbot interaction.
        Reward: +10 completed order, -1 normal interaction without order.
        NOTE: this reward is about the outcome of the action, not intent
        classification accuracy.
        """
        try:
            normalized_query = user_message.strip().lower()[:200]
            query_hash = hashlib.md5(normalized_query.encode("utf-8")).hexdigest()

            cursor = self.db.cursor()
            cursor.execute("""
                INSERT INTO learned_patterns
                (query_hash, user_query, detected_intent, confidence,
                 was_correct, corrected_intent, times_encountered, last_seen)
                VALUES (%s, %s, %s, %s, %s, %s, 1, %s)
                ON DUPLICATE KEY UPDATE
                    times_encountered = times_encountered + 1,
                    confidence = (confidence + VALUES(confidence)) / 2,
                    detected_intent = VALUES(detected_intent),
                    was_correct = VALUES(was_correct),
                    last_seen = VALUES(last_seen)
            """, (
                query_hash, user_message[:200], intent, confidence,
                bool(user_completed_order), None, datetime.now()
            ))
            self.db.commit()
            cursor.close()

            if response_style is None:
                response_style = self.get_best_response_style(user_message, intent, confidence)

            state = self._get_state(user_message, intent, confidence)
            reward = 10 if user_completed_order else -1 #calcluate reward

            new_q = self._update_q_value(state, response_style, reward) #update q value
            self._save_reward(session_id, state, response_style, reward, new_q, source) #save learning

        except Exception as e:
            print(f"[Q-LEARNING] Interaction error: {e}")

    # ---------------- LEARN FROM CUSTOMER FEEDBACK ----------------

    def learn_from_feedback(
        self, session_id: str, rating: int, user_message: str = "",
        intent: str = "feedback", confidence: float = 1.0, response_style: str = None
    ):
        """
        Learn from customer rating.
        Reward mapping: 5★ -> +10, 4★ -> +7, 3★ -> +2, 2★ -> -5, 1★ -> -10
        """
        try:
            rating = max(1, min(5, int(rating)))
            reward_map = {1: -10, 2: -5, 3: 2, 4: 7, 5: 10}
            reward = reward_map[rating]

            if response_style is None:
                response_style = self.get_best_response_style(user_message, intent, confidence)

            state = self._get_state(user_message, intent, confidence)
            new_q = self._update_q_value(state, response_style, reward)
            self._save_reward(session_id, state, response_style, reward, new_q, "feedback")

            print(f"[Q-LEARNING] Feedback {rating}/5 -> reward {reward} -> Q={new_q}")
            return new_q

        except Exception as e:
            print(f"[Q-LEARNING] Feedback learning error: {e}")
            return None

    # ---------------- LEARN FROM CHATBOT CORRECTION ----------------

    def learn_from_correction(
        self, session_id: str, user_message: str,
        detected_intent: str, corrected_intent: str, confidence: float
    ):
        """
        Learn when the chatbot's predicted intent is corrected.
        Example: "where are you located?" predicted as recommendation,
        corrected to location. This is a strong learning signal.
        Correct prediction -> +5, incorrect prediction -> -10
        """
        try:
            normalized_query = user_message.strip().lower()[:200]
            query_hash = hashlib.md5(normalized_query.encode("utf-8")).hexdigest()

            detected_intent = detected_intent.strip().lower()
            corrected_intent = corrected_intent.strip().lower()

            if detected_intent == corrected_intent:
                reward, was_correct = 5, True
            else:
                reward, was_correct = -10, False

            cursor = self.db.cursor()
            cursor.execute("""
                INSERT INTO learned_patterns
                (query_hash, user_query, detected_intent, confidence,
                 was_correct, corrected_intent, times_encountered, last_seen)
                VALUES (%s, %s, %s, %s, %s, %s, 1, %s)
                ON DUPLICATE KEY UPDATE
                    detected_intent = VALUES(detected_intent),
                    confidence = (confidence + VALUES(confidence)) / 2,
                    was_correct = VALUES(was_correct),
                    corrected_intent = VALUES(corrected_intent),
                    times_encountered = times_encountered + 1,
                    last_seen = VALUES(last_seen)
            """, (
                query_hash, user_message[:200], detected_intent, confidence,
                was_correct, corrected_intent, datetime.now()
            ))
            self.db.commit()
            cursor.close()

            state = self._get_state(user_message, detected_intent, confidence)
            action = f"intent_{corrected_intent}"  # separate action namespace from response styles

            new_q = self._update_q_value(state, action, reward)
            self._save_reward(session_id, state, action, reward, new_q, "correction")

            print(f"[Q-LEARNING] Correction: {detected_intent} -> {corrected_intent} "
                  f"| reward={reward} | Q={new_q}")
            return new_q

        except Exception as e:
            print(f"[Q-LEARNING] Correction error: {e}")
            return None

    # ---------------- GET BEST INTENT FROM LEARNED CORRECTIONS ----------------

    def get_learned_intent(self, user_message: str):
        """
        Check whether this query has previously been corrected/learned.
        Returns the learned corrected intent when enough evidence exists.
        """
        try:
            normalized_query = user_message.strip().lower()[:200]
            query_hash = hashlib.md5(normalized_query.encode("utf-8")).hexdigest()

            cursor = self.db.cursor(dictionary=True)
            cursor.execute("""
                SELECT corrected_intent, detected_intent, confidence,
                       was_correct, times_encountered
                FROM learned_patterns
                WHERE query_hash = %s
                LIMIT 1
            """, (query_hash,))
            row = cursor.fetchone()
            cursor.close()

            if not row:
                return None

            return row.get("corrected_intent") or row.get("detected_intent")

        except Exception as e:
            print(f"[Q-LEARNING] Learned intent error: {e}")
            return None

    # ---------------- Q-TABLE SNAPSHOT ----------------

    def get_q_table_snapshot(self, limit: int = 30) -> list:
        """Return current Q-table for dashboard."""
        rows = [
            {"state": state, "action": action, "q_value": round(value, 4)}
            for state, actions in self.q_table.items()
            for action, value in actions.items()
        ]
        rows.sort(key=lambda r: abs(r["q_value"]), reverse=True)
        return rows[:limit]

    # ---------------- REWARD HISTORY ----------------

    def get_reward_history(self, limit: int = 50) -> list:
        """Return recent reward events, oldest first for chart rendering."""
        try:
            cursor = self.db.cursor(dictionary=True)
            cursor.execute("""
                SELECT id, session_id, state_repr, action, reward, q_value, source, created_at
                FROM reward_log
                ORDER BY id DESC
                LIMIT %s
            """, (limit,))
            rows = cursor.fetchall() or []
            cursor.close()

            rows.reverse()
            for row in rows:
                row["created_at"] = str(row["created_at"])

            return rows

        except Exception as e:
            print(f"[Q-LEARNING] Reward history error: {e}")
            return []

    # ---------------- LEARNING STATISTICS ----------------

    def get_learning_statistics(self):
        """Return statistics for admin dashboard."""
        try:
            cursor = self.db.cursor(dictionary=True)

            cursor.execute("""
                SELECT
                    COUNT(*) AS total_events,
                    SUM(CASE WHEN reward > 0 THEN 1 ELSE 0 END) AS positive_events,
                    SUM(CASE WHEN reward < 0 THEN 1 ELSE 0 END) AS negative_events,
                    AVG(reward) AS average_reward,
                    MAX(q_value) AS highest_q_value,
                    MIN(q_value) AS lowest_q_value
                FROM reward_log
            """)
            reward_stats = cursor.fetchone()

            cursor.execute("""
                SELECT
                    COUNT(*) AS total_patterns,
                    SUM(CASE WHEN was_correct = 1 THEN 1 ELSE 0 END) AS correct_patterns
                FROM learned_patterns
            """)
            pattern_stats = cursor.fetchone()
            cursor.close()

            total = reward_stats["total_events"] or 0
            positive = reward_stats["positive_events"] or 0
            reward_success_rate = (positive / total * 100) if total > 0 else 0

            pattern_total = pattern_stats["total_patterns"] or 0
            correct_patterns = pattern_stats["correct_patterns"] or 0
            intent_accuracy = (correct_patterns / pattern_total * 100) if pattern_total > 0 else 0

            return {
                "total_events": total,
                "positive_events": positive,
                "negative_events": reward_stats["negative_events"] or 0,
                "average_reward": round(reward_stats["average_reward"] or 0, 3),
                "highest_q_value": round(reward_stats["highest_q_value"] or 0, 3),
                "lowest_q_value": round(reward_stats["lowest_q_value"] or 0, 3),
                "intent_accuracy": round(intent_accuracy, 2),
                "reward_success_rate": round(reward_success_rate, 2),
            }

        except Exception as e:
            print(f"[Q-LEARNING] Statistics error: {e}")
            return {
                "total_events": 0, "positive_events": 0, "negative_events": 0,
                "average_reward": 0, "highest_q_value": 0, "lowest_q_value": 0,
                "intent_accuracy": 0, "reward_success_rate": 0,
            }

    # ---------------- WEEKLY REPORT ----------------

    def get_weekly_improvement_report(self) -> str:
        """Generate a weekly learning report."""
        try:
            cursor = self.db.cursor(dictionary=True)
            last_week = datetime.now() - timedelta(days=7)

            cursor.execute("""
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN was_correct = 1 THEN 1 ELSE 0 END) AS correct,
                    AVG(confidence) AS avg_conf
                FROM learned_patterns
                WHERE last_seen > %s
            """, (last_week,))
            stats = cursor.fetchone()

            cursor.execute("""
                SELECT
                    COUNT(*) AS rewards,
                    SUM(CASE WHEN reward > 0 THEN reward ELSE 0 END) AS positive_reward,
                    SUM(CASE WHEN reward < 0 THEN reward ELSE 0 END) AS negative_reward
                FROM reward_log
                WHERE created_at > %s
            """, (last_week,))
            reward_stats = cursor.fetchone()
            cursor.close()

            total = stats["total"] or 0
            correct = stats["correct"] or 0
            accuracy = (correct / total * 100) if total > 0 else 0
            avg_conf = stats["avg_conf"] or 0

            rewards = reward_stats["rewards"] or 0
            positive_reward = reward_stats["positive_reward"] or 0
            negative_reward = reward_stats["negative_reward"] or 0

            return f"""
📊 Weekly Q-Learning Performance

• Intent patterns: {total}
• Intent accuracy: {accuracy:.1f}%
• Average confidence: {avg_conf:.2f}

🧠 Reinforcement Learning:
• Reward events: {rewards}
• Positive reward: {positive_reward:.1f}
• Negative reward: {negative_reward:.1f}

✅ The chatbot is learning from:
• Customer orders
• Customer ratings
• Chatbot corrections
"""

        except Exception as e:
            return f"Error generating report: {e}"