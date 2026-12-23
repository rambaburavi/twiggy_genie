import React, { useEffect, useState } from "react";
import { Menu, ShoppingBag, X } from "lucide-react";
import { CartPanel } from "./components/CartPanel";
import { ChatPanel } from "./components/ChatPanel";
import { OrdersPanel } from "./components/OrdersPanel";
import { ProfilePanel } from "./components/ProfilePanel";
import { Sidebar, type NavTab } from "./components/Sidebar";
import { AuthPage } from "./pages/AuthPage";
import { fetchCart, getMe, getStoredToken, logout, setStoredToken } from "./services/api";
import type { Cart, UserProfile } from "./types";

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [booting, setBooting] = useState(true);
  const [activeTab, setActiveTab] = useState<NavTab>("chat");
  const [cart, setCart] = useState<Cart | null>(null);
  const [ordersRefresh, setOrdersRefresh] = useState(0);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setBooting(false);
      return;
    }
    getMe()
      .then((u) => {
        setUser(u);
        return fetchCart();
      })
      .then((c) => setCart(c))
      .catch(() => setStoredToken(null))
      .finally(() => setBooting(false));
  }, []);

  const handleAuthenticated = async (u: UserProfile) => {
    setUser(u);
    try {
      const c = await fetchCart();
      setCart(c);
    } catch {
      // ignore
    }
  };

  const handleLogout = async () => {
    await logout();
    setUser(null);
    setCart(null);
  };

  const handleOrderPlaced = async () => {
    setOrdersRefresh((n) => n + 1);
    try {
      const c = await fetchCart();
      setCart(c);
    } catch {
      // ignore
    }
  };

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#FAF8F5] text-stone-500 text-sm">
        Loading Twiggy Genie...
      </div>
    );
  }

  if (!user) {
    return <AuthPage onAuthenticated={handleAuthenticated} />;
  }

  return (
    <div className="h-screen w-screen overflow-hidden flex flex-col lg:grid lg:grid-cols-[260px_1fr_340px] bg-[#FAF8F5]">
      {/* Mobile top bar */}
      <div className="lg:hidden bg-[#231538] text-white px-4 py-3 flex items-center justify-between">
        <button onClick={() => setMobileMenuOpen(true)} className="p-1">
          <Menu className="w-5 h-5" />
        </button>
        <span className="font-bold text-sm">Twiggy Genie</span>
        <button
          onClick={() => setMobileCartOpen(true)}
          className="relative p-1 flex items-center gap-1"
        >
          <ShoppingBag className="w-5 h-5" />
          {(cart?.item_count ?? 0) > 0 && (
            <span className="text-xs bg-[#E85D2A] px-1.5 rounded-full font-bold">
              {cart?.item_count}
            </span>
          )}
        </button>
      </div>

      {/* Left Sidebar (Desktop) */}
      <div className="hidden lg:block h-full overflow-hidden">
        <Sidebar
          user={user}
          activeTab={activeTab}
          onSelectTab={setActiveTab}
          onLogout={handleLogout}
        />
      </div>

      {/* Mobile Sidebar Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-72 h-full">
            <Sidebar
              user={user}
              activeTab={activeTab}
              onSelectTab={(tab) => {
                setActiveTab(tab);
                setMobileMenuOpen(false);
              }}
              onLogout={handleLogout}
            />
          </div>
          <div
            className="flex-1 bg-black/40"
            onClick={() => setMobileMenuOpen(false)}
          />
        </div>
      )}

      {/* Center Panel */}
      <main className="flex-1 h-full overflow-hidden">
        {activeTab === "chat" && (
          <ChatPanel
            user={user}
            onCartUpdated={setCart}
            onOrderPlaced={handleOrderPlaced}
          />
        )}
        {activeTab === "orders" && <OrdersPanel refreshTrigger={ordersRefresh} />}
        {activeTab === "profile" && (
          <ProfilePanel
            user={user}
            onProfileUpdated={(u) => {
              setUser(u);
              fetchCart().then(setCart).catch(() => {});
            }}
          />
        )}
      </main>

      {/* Right Cart Panel (Desktop) */}
      <div className="hidden lg:block h-full overflow-hidden">
        <CartPanel
          cart={cart}
          onCartUpdated={setCart}
          onOrderPlaced={handleOrderPlaced}
        />
      </div>

      {/* Mobile Cart Drawer */}
      {mobileCartOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex justify-end">
          <div
            className="flex-1 bg-black/40"
            onClick={() => setMobileCartOpen(false)}
          />
          <div className="w-80 h-full bg-white relative">
            <button
              onClick={() => setMobileCartOpen(false)}
              className="absolute top-3 right-3 z-10 p-1 text-stone-500"
            >
              <X className="w-5 h-5" />
            </button>
            <CartPanel
              cart={cart}
              onCartUpdated={setCart}
              onOrderPlaced={handleOrderPlaced}
            />
          </div>
        </div>
      )}
    </div>
  );
}
