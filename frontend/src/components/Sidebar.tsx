import React from "react";
import {
  Clock,
  LogOut,
  MessageSquare,
  Shield,
  Sparkles,
  User as UserIcon,
} from "lucide-react";
import type { UserProfile } from "../types";

export type NavTab = "chat" | "orders" | "profile";

interface SidebarProps {
  user: UserProfile;
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  onLogout: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  user,
  activeTab,
  onSelectTab,
  onLogout,
}) => {
  const navItems: Array<{ id: NavTab; label: string; icon: React.ReactNode }> = [
    { id: "chat", label: "Genie Chat", icon: <MessageSquare className="w-4 h-4" /> },
    { id: "orders", label: "Order History", icon: <Clock className="w-4 h-4" /> },
    { id: "profile", label: "Profile & Guardrails", icon: <UserIcon className="w-4 h-4" /> },
  ];

  return (
    <aside className="bg-[#231538] text-white flex flex-col justify-between h-full w-full p-4">
      <div>
        <div className="flex items-center gap-2.5 px-2 py-2 mb-6">
          <div className="w-9 h-9 rounded-xl bg-[#E85D2A] flex items-center justify-center shrink-0">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="font-bold text-base leading-tight">Twiggy Genie</div>
            <div className="text-[11px] text-purple-300">MCP + Gemini Agent</div>
          </div>
        </div>

        <nav className="space-y-1">
          {navItems.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onSelectTab(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition ${
                  active
                    ? "bg-[#3B1F5E] text-white shadow-sm border border-purple-400/20"
                    : "text-purple-200 hover:bg-white/5 hover:text-white"
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="mt-6 rounded-xl bg-white/5 border border-white/10 p-3 text-xs space-y-1.5">
          <div className="flex items-center gap-1.5 text-purple-200 font-semibold">
            <Shield className="w-3.5 h-3.5 text-[#E85D2A]" />
            Active Safety Profile
          </div>
          <div className="text-purple-100">
            Diet: <span className="font-semibold uppercase">{user.diet}</span>
          </div>
          <div className="text-purple-100">
            City: <span className="font-semibold">{user.city}</span>
          </div>
          <div className="text-purple-100">
            Budget: <span className="font-semibold">₹{user.default_budget}</span>
          </div>
          <div className="text-purple-200">
            Allergens:{" "}
            <span className="font-mono text-[11px]">
              {user.allergens.length > 0 ? user.allergens.join(", ") : "none"}
            </span>
          </div>
        </div>
      </div>

      <div className="pt-4 border-t border-white/10">
        <div className="px-2 mb-3">
          <div className="text-sm font-semibold truncate">{user.name}</div>
          <div className="text-xs text-purple-300 truncate">{user.email}</div>
        </div>
        <button
          onClick={onLogout}
          className="w-full flex items-center gap-2 px-3 py-2 rounded-xl text-xs font-medium text-purple-200 hover:bg-white/10 hover:text-white transition"
        >
          <LogOut className="w-4 h-4" />
          Sign Out
        </button>
      </div>
    </aside>
  );
};
