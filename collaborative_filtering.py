# ==========================================
# COLLABORATIVE FILTERING ENGINE v2
# Item-Item CF on real purchase co-occurrence
# Fixes: empty-data edge cases, refresh strategy, proper admin stats
# ==========================================

import numpy as np
from collections import defaultdict
from sklearn.metrics.pairwise import cosine_similarity
import pandas as pd
from typing import List, Tuple, Dict, Optional
import database


class CollaborativeFiltering:
    """
    Item-Item Collaborative Filtering based on order co-purchase patterns.

    Improvements over v1:
    - Handles cold-start gracefully (single-item orders, sparse data)
    - Co-occurrence count matrix as supplement to cosine similarity
    - Refresh on demand without full re-init
    - Rich stats for admin dashboard
    """

    def __init__(self):
        self.item_similarity_matrix: Optional[np.ndarray] = None
        self.co_occurrence_matrix: Optional[np.ndarray] = None
        self.item_ids: List[str] = []
        self.item_to_idx: Dict[str, int] = {}
        self.idx_to_item: Dict[int, str] = {}
        self.last_updated = None
        self.has_data = False
        self.total_orders_analyzed = 0

    # ─── Build matrix ────────────────────────────────────────────────────────

    def build_similarity_matrix(self) -> bool:
        """Build item-item similarity + co-occurrence matrices from purchase history."""
        try:
            conn = database.connect()
            query = """
                SELECT oi.item_name, oi.order_id, oi.quantity
                FROM order_items oi
                JOIN orders o ON o.id = oi.order_id
                WHERE o.order_status IN ('delivered', 'pending')
                ORDER BY o.date DESC
                LIMIT 5000
            """
            df = pd.read_sql(query, conn)
            conn.close()

            if df.empty:
                print("⚠️ CF: No order data available")
                self.has_data = False
                return False

            self.total_orders_analyzed = df['order_id'].nunique()

            # Require at least 2 orders with 2+ items for meaningful CF
            multi_item_orders = df.groupby('order_id').filter(lambda g: len(g) > 1)
            if multi_item_orders.empty or multi_item_orders['order_id'].nunique() < 2:
                print(f"⚠️ CF: Need multi-item orders for similarity. Found {self.total_orders_analyzed} orders.")
                # Still set item list so we can track popular items
                self.item_ids = sorted(df['item_name'].unique().tolist())
                self.item_to_idx = {item: idx for idx, item in enumerate(self.item_ids)}
                self.idx_to_item = {idx: item for idx, item in enumerate(self.item_ids)}
                self.has_data = False
                return False

            # Build binary purchase matrix (order × item)
            # Using binarized presence (not quantity) for better similarity
            user_item = pd.crosstab(df['order_id'], df['item_name'])
            # Binarize
            user_item_binary = (user_item > 0).astype(float)

            if user_item_binary.shape[1] < 2:
                print("⚠️ CF: Not enough unique items")
                self.has_data = False
                return False

            items = list(user_item_binary.columns)
            self.item_ids = items
            self.item_to_idx = {item: idx for idx, item in enumerate(items)}
            self.idx_to_item = {idx: item for idx, item in enumerate(items)}

            item_matrix = user_item_binary.values.T  # shape: (n_items, n_orders)

            # Cosine similarity between items
            self.item_similarity_matrix = cosine_similarity(item_matrix)
            np.fill_diagonal(self.item_similarity_matrix, 0)  # self-similarity = 0

            # Co-occurrence count matrix
            co = item_matrix @ item_matrix.T  # (n_items, n_items)
            np.fill_diagonal(co, 0)
            self.co_occurrence_matrix = co

            self.has_data = True
            self.last_updated = pd.Timestamp.now()

            print(f"✅ CF Ready: {len(self.item_ids)} items, "
                  f"{self.total_orders_analyzed} orders analyzed")
            return True

        except Exception as e:
            print(f"❌ CF build error: {e}")
            import traceback
            traceback.print_exc()
            self.has_data = False
            return False

    # ─── Similarity queries ──────────────────────────────────────────────────

    def get_similar_items(self, item_name: str, top_n: int = 5, #Looks up the item in the similarity matrix Finds all other items with high similarity scores
                           min_score: float = 0.1) -> List[Tuple[str, float]]:
        """Return items most similar to item_name by cosine similarity."""
        if not self.has_data or item_name not in self.item_to_idx:
            return []

        idx = self.item_to_idx[item_name]
        sims = self.item_similarity_matrix[idx]

        results = [
            (self.idx_to_item[i], float(sims[i]))
            for i in range(len(sims))
            if i != idx and sims[i] >= min_score
        ]
        results.sort(key=lambda x: x[1], reverse=True)
        return results[:top_n]

    def get_collaborative_recommendations( #Takes the user's current cart items and Uses learned similarities to find related items
        self,
        cart_items: List[str],
        limit: int = 3,
        exclude: Optional[List[str]] = None,
    ) -> List[Tuple[str, float, int]]:
        """
        Aggregate recommendations for a list of cart items.
        Returns list of (item_name, score, confidence_pct).
        """
        if not self.has_data or not cart_items:
            return []

        exclude_set = set(cart_items) | set(exclude or [])
        valid = [i for i in cart_items if i in self.item_to_idx]
        if not valid:
            return []

        # Aggregate similarity scores weighted by co-occurrence
        scores: Dict[str, float] = defaultdict(float)
        counts: Dict[str, int] = defaultdict(int)

        for item in valid:
            similar = self.get_similar_items(item, top_n=10)
            for rec, score in similar:
                if rec not in exclude_set:
                    # Weight by co-occurrence count for stability
                    co_count = self._get_co_occurrence(item, rec)
                    weighted = score * (1 + 0.1 * min(co_count, 5))
                    scores[rec] += weighted
                    counts[rec] += 1

        if not scores:
            return []

        # Sort and build result
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:limit]
        result = []
        for item, score in ranked:
            # Confidence: blend of similarity score and order frequency
            conf = min(95, max(10, int(score * 80 + counts[item] * 5)))
            result.append((item, score, conf))
        return result

    def _get_co_occurrence(self, item_a: str, item_b: str) -> int:
        """Return raw co-occurrence count between two items."""
        if self.co_occurrence_matrix is None:
            return 0
        if item_a not in self.item_to_idx or item_b not in self.item_to_idx:
            return 0
        ia, ib = self.item_to_idx[item_a], self.item_to_idx[item_b]
        return int(self.co_occurrence_matrix[ia][ib])

    def get_frequently_bought_together(self, item_name: str, limit: int = 3) -> List[str]:
        """Simple wrapper for 'frequently bought together' display."""
        return [item for item, _ in self.get_similar_items(item_name, limit)]

    # ─── Admin stats ─────────────────────────────────────────────────────────

    def get_top_item_pairs(self, limit: int = 10) -> List[Dict]:
        """Top correlated item pairs for admin dashboard."""
        if not self.has_data:
            return []

        pairs: Dict[str, Dict] = {}
        for i, item in enumerate(self.item_ids):
            similar = self.get_similar_items(item, top_n=3, min_score=0.2)
            for sim_item, score in similar:
                key = "_".join(sorted([item, sim_item]))
                if key not in pairs:
                    co = self._get_co_occurrence(item, sim_item)
                    pairs[key] = {
                        'item': item.replace('_', ' ').title(),
                        'frequently_bought_with': sim_item.replace('_', ' ').title(),
                        'similarity_score': round(score * 100, 1),
                        'co_occurrences': co,
                        'strength': ('High' if score > 0.7 else
                                     'Medium' if score > 0.4 else 'Low'),
                    }

        return sorted(pairs.values(), key=lambda x: x['similarity_score'], reverse=True)[:limit]

    def get_popular_items(self, limit: int = 5) -> List[Dict]:
        """Items appearing most often in orders (for cold-start recommendations)."""
        try:
            conn = database.connect()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("""
                SELECT item_name, SUM(quantity) as total_sold, COUNT(DISTINCT order_id) as order_count
                FROM order_items
                GROUP BY item_name
                ORDER BY total_sold DESC
                LIMIT %s
            """, (limit,))
            rows = cursor.fetchall()
            conn.close()
            return rows or []
        except Exception as e:
            print(f"CF popular items error: {e}")
            return []

    def get_stats(self) -> Dict:
        """Stats for admin dashboard."""
        return {
            'has_data': self.has_data,
            'total_items': len(self.item_ids),
            'total_orders_analyzed': self.total_orders_analyzed,
            'last_updated': str(self.last_updated) if self.last_updated else None,
            'matrix_size': (f"{len(self.item_ids)} × {len(self.item_ids)}"
                            if self.has_data else "N/A"),
            'status': ('Active' if self.has_data else
                       'Warming up – more orders needed'),
        }

    def refresh(self) -> bool:
        """Force rebuild of similarity matrix."""
        print("🔄 Refreshing CF matrix…")
        return self.build_similarity_matrix()