export type DietType = "veg" | "nonveg" | "jain" | "eggetarian";

export interface UserProfile {
  id: number;
  email: string;
  name: string;
  diet: DietType | string;
  allergens: string[];
  city: string;
  address: string;
  lat: number | null;
  lng: number | null;
  default_budget: number;
  is_eval_user?: boolean;
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  restaurant_name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  veg_type: string;
  spice_level: number;
  allergens: string[];
}

export interface Cart {
  user_id: number;
  restaurant_id: string | null;
  restaurant_name: string | null;
  items: CartItem[];
  item_count: number;
  total_amount: number;
  budget_limit: number;
  eta_minutes: number | null;
}

export interface OrderPreview {
  confirmation_id: string;
  restaurant_id: string;
  restaurant_name: string;
  items: CartItem[];
  total_amount: number;
  eta_minutes: number;
  delivery_address: string;
  requires_high_value_ack: boolean;
  expires_at: string;
  message: string;
}

export interface Order {
  id: string;
  user_id: number;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  items: Array<{
    dish_id: string;
    dish_name: string;
    quantity: number;
    unit_price: number;
    line_total: number;
  }>;
  total_amount: number;
  eta_minutes: number;
  delivery_address: string;
  created_at: string;
  updated_at: string;
  message?: string;
}

export interface ToolTraceEntry {
  name: string;
  args: Record<string, unknown>;
  ok?: boolean;
  result?: unknown;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  toolTrace?: ToolTraceEntry[];
  streaming?: boolean;
  error?: boolean;
}
