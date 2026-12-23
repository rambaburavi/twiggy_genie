import React, { useEffect, useState } from "react";
import { Clock, RefreshCw, XCircle } from "lucide-react";
import { cancelOrder, listOrders } from "../services/api";
import type { Order } from "../types";

export const OrdersPanel: React.FC<{ refreshTrigger: number }> = ({ refreshTrigger }) => {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setError(null);
      const data = await listOrders();
      setOrders(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load orders");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 8000);
    return () => clearInterval(timer);
  }, [refreshTrigger]);

  const handleCancel = async (id: string) => {
    try {
      setError(null);
      await cancelOrder(id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cannot cancel order");
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-[#1C1917]">Order History & Live Tracking</h2>
          <p className="text-xs text-stone-500">Auto-refreshes every 8 seconds</p>
        </div>
        <button
          onClick={load}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-white border border-stone-200 hover:bg-stone-50"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-sm text-stone-500">Loading orders...</div>
      ) : orders.length === 0 ? (
        <div className="rounded-2xl bg-white border border-stone-200 p-8 text-center text-stone-500 text-sm">
          No orders yet. Ask Genie to place your first order!
        </div>
      ) : (
        <div className="space-y-3">
          {orders.map((order) => {
            const cancellable = order.status === "PLACED" || order.status === "ACCEPTED";
            return (
              <div
                key={order.id}
                className="rounded-2xl bg-white border border-stone-200 p-4 space-y-3 shadow-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-mono text-xs text-stone-500">{order.id}</div>
                    <div className="font-bold text-base text-[#3B1F5E]">
                      {order.restaurant_name}
                    </div>
                  </div>
                  <span
                    className={`px-3 py-1 rounded-full text-xs font-bold ${
                      order.status === "DELIVERED"
                        ? "bg-emerald-100 text-emerald-800"
                        : order.status === "CANCELLED"
                        ? "bg-red-100 text-red-700"
                        : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {order.status}
                  </span>
                </div>

                <div className="text-xs text-stone-600 space-y-1">
                  {order.items.map((it) => (
                    <div key={it.dish_id} className="flex justify-between">
                      <span>
                        {it.quantity}x {it.dish_name}
                      </span>
                      <span className="font-medium">₹{it.line_total}</span>
                    </div>
                  ))}
                </div>

                <div className="pt-2 border-t border-stone-100 flex items-center justify-between text-xs">
                  <div className="flex items-center gap-3 text-stone-500">
                    <span className="flex items-center gap-1">
                      <Clock className="w-3.5 h-3.5" />
                      ETA {order.eta_minutes}m
                    </span>
                    <span>• {order.delivery_address}</span>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="font-bold text-sm text-stone-900">
                      ₹{order.total_amount}
                    </span>
                    {cancellable && (
                      <button
                        onClick={() => handleCancel(order.id)}
                        className="flex items-center gap-1 text-red-600 hover:text-red-700 font-semibold"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        Cancel
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
