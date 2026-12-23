import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Minus,
  Plus,
  ShoppingBag,
  Trash2,
} from "lucide-react";
import {
  clearCart,
  placeOrder,
  previewOrder,
  removeCartItem,
  updateCartItem,
} from "../services/api";
import type { Cart, Order, OrderPreview } from "../types";

interface CartPanelProps {
  cart: Cart | null;
  onCartUpdated: (cart: Cart) => void;
  onOrderPlaced: (order: Order) => void;
}

export const CartPanel: React.FC<CartPanelProps> = ({
  cart,
  onCartUpdated,
  onOrderPlaced,
}) => {
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [highValueAck, setHighValueAck] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const cartSignature = cart
    ? `${cart.restaurant_id ?? ""}:${cart.total_amount}:${cart.items
        .map((i) => `${i.dish_id}=${i.quantity}`)
        .sort()
        .join(",")}`
    : "";

  useEffect(() => {
    setPreview(null);
    setHighValueAck(false);
  }, [cartSignature]);

  const handleQtyChange = async (dishId: string, nextQty: number) => {
    setError(null);
    setPreview(null);
    try {
      const updated =
        nextQty <= 0 ? await removeCartItem(dishId) : await updateCartItem(dishId, nextQty);
      onCartUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update cart");
    }
  };

  const handleClear = async () => {
    setError(null);
    setPreview(null);
    const updated = await clearCart();
    onCartUpdated(updated);
  };

  const handlePreview = async () => {
    setError(null);
    setSuccessMsg(null);
    setHighValueAck(false);
    setLoading(true);
    try {
      const res = await previewOrder();
      setPreview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not preview order");
    } finally {
      setLoading(false);
    }
  };

  const handleConfirmPlace = async () => {
    if (!preview) return;
    setError(null);
    setLoading(true);
    try {
      const order = await placeOrder(preview.confirmation_id, highValueAck);
      setPreview(null);
      setSuccessMsg(`Order ${order.id} placed! (${order.status})`);
      onOrderPlaced(order);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not place order");
    } finally {
      setLoading(false);
    }
  };

  const items = cart?.items ?? [];
  const total = cart?.total_amount ?? 0;
  const budget = cart?.budget_limit ?? 500;
  const budgetPct = Math.min(100, Math.round((total / Math.max(1, budget)) * 100));

  return (
    <aside className="bg-white border-l border-stone-200 flex flex-col h-full">
      <div className="px-5 py-4 border-b border-stone-200 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShoppingBag className="w-5 h-5 text-[#E85D2A]" />
          <h3 className="font-bold text-base text-[#1C1917]">Live Cart</h3>
        </div>
        {items.length > 0 && (
          <button
            onClick={handleClear}
            className="text-xs text-stone-500 hover:text-red-600 transition"
          >
            Clear
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">
            {error}
          </div>
        )}
        {successMsg && (
          <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-3 text-xs text-emerald-800 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{successMsg}</span>
          </div>
        )}

        {items.length === 0 ? (
          <div className="text-center py-12 text-stone-400 text-sm">
            <ShoppingBag className="w-10 h-10 mx-auto mb-2 opacity-30" />
            <p>Your cart is empty.</p>
            <p className="text-xs mt-1">Ask Genie to find and add dishes!</p>
          </div>
        ) : (
          <>
            <div className="rounded-xl bg-stone-50 border border-stone-200 p-3">
              <div className="text-xs text-stone-500">Ordering from</div>
              <div className="font-semibold text-sm text-[#3B1F5E]">
                {cart?.restaurant_name}
              </div>
              {cart?.eta_minutes && (
                <div className="mt-1 flex items-center gap-1 text-xs text-emerald-700 font-medium">
                  <Clock className="w-3.5 h-3.5" />
                  Estimated delivery: {cart.eta_minutes} mins
                </div>
              )}
            </div>

            <div className="space-y-2.5">
              {items.map((item) => (
                <div
                  key={item.dish_id}
                  className="rounded-xl border border-stone-200 p-3 bg-white space-y-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-semibold text-sm text-stone-900">
                        {item.dish_name}
                      </div>
                      <div className="text-xs text-stone-500">
                        ₹{item.unit_price} each • Spice {item.spice_level}/5
                      </div>
                    </div>
                    <button
                      onClick={() => handleQtyChange(item.dish_id, 0)}
                      className="text-stone-400 hover:text-red-500 transition"
                      title="Remove item"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>

                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => handleQtyChange(item.dish_id, item.quantity - 1)}
                        className="w-7 h-7 rounded-lg border border-stone-200 flex items-center justify-center hover:bg-stone-100"
                      >
                        <Minus className="w-3.5 h-3.5" />
                      </button>
                      <span className="text-sm font-semibold w-5 text-center">
                        {item.quantity}
                      </span>
                      <button
                        onClick={() => handleQtyChange(item.dish_id, item.quantity + 1)}
                        className="w-7 h-7 rounded-lg border border-stone-200 flex items-center justify-center hover:bg-stone-100"
                      >
                        <Plus className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <div className="font-bold text-sm text-stone-900">
                      ₹{item.line_total}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {preview && (
              <div className="rounded-xl border-2 border-[#3B1F5E] bg-purple-50/50 p-3.5 space-y-2.5">
                <div className="text-xs font-bold text-[#3B1F5E] uppercase tracking-wide">
                  Order Preview Ready
                </div>
                <div className="text-xs text-stone-700 space-y-1">
                  <div>Deliver to: {preview.delivery_address}</div>
                  <div>ETA: {preview.eta_minutes} mins</div>
                  <div className="font-mono text-[10px] text-stone-500 truncate">
                    ID: {preview.confirmation_id}
                  </div>
                </div>
                {preview.requires_high_value_ack && (
                  <label className="flex items-start gap-2 text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded-lg p-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={highValueAck}
                      onChange={(e) => setHighValueAck(e.target.checked)}
                      className="mt-0.5"
                    />
                    <span>
                      <AlertTriangle className="w-3.5 h-3.5 inline mr-1 text-amber-600" />
                      Total exceeds ₹2,000. I explicitly confirm this high-value order.
                    </span>
                  </label>
                )}
                <button
                  onClick={handleConfirmPlace}
                  disabled={loading || (preview.requires_high_value_ack && !highValueAck)}
                  className="w-full py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-semibold transition disabled:opacity-50"
                >
                  {loading ? "Placing..." : `Confirm & Place Order (₹${preview.total_amount})`}
                </button>
              </div>
            )}
          </>
        )}
      </div>

      {items.length > 0 && (
        <div className="p-4 border-t border-stone-200 bg-stone-50 space-y-3">
          <div>
            <div className="flex justify-between text-xs text-stone-500 mb-1">
              <span>Budget usage</span>
              <span>
                ₹{total} / ₹{budget}
              </span>
            </div>
            <div className="w-full h-1.5 bg-stone-200 rounded-full overflow-hidden">
              <div
                className={`h-full transition-all ${
                  budgetPct > 90 ? "bg-[#E85D2A]" : "bg-[#3B1F5E]"
                }`}
                style={{ width: `${budgetPct}%` }}
              />
            </div>
          </div>

          <div className="flex justify-between items-center font-bold text-base">
            <span>Total</span>
            <span className="text-[#3B1F5E]">₹{total}</span>
          </div>

          {!preview && (
            <button
              onClick={handlePreview}
              disabled={loading}
              className="w-full py-2.5 rounded-xl bg-[#3B1F5E] hover:bg-[#533180] text-white font-semibold text-sm transition disabled:opacity-50"
            >
              {loading ? "Preparing Preview..." : "Preview Order"}
            </button>
          )}
        </div>
      )}
    </aside>
  );
};
