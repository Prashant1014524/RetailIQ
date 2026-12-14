import { useQuery } from "@tanstack/react-query";

export const API = import.meta.env.VITE_API_BASE ?? "/api/v1";

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, options);
  const data = await response.json();
  if (!response.ok) {
    const detail = data.detail;
    const message = Array.isArray(detail)
      ? detail.map((item: { msg: string }) => item.msg).join(" ")
      : detail ?? "The API could not complete this request.";
    throw new Error(message);
  }
  return data as T;
}

export function useApi<T>(path: string) {
  return useQuery({ queryKey: [path], queryFn: () => request<T>(path), retry: false, staleTime: 30_000 });
}

export function predict<T>(path: string, payload: Record<string, string | number>) {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export type Datum = {
  name: string;
  revenue: number;
  customers: number;
  average_spend: number;
  review_rating: number | null;
  discounted_share: number;
};

export type Row = Record<string, string | number | boolean | null>;
export type Paged = { items: Row[]; total: number; offset: number; limit: number };

export type Model = {
  id: string;
  dataset_id: string;
  category: string;
  algorithm: string;
  version: string;
  trained_at: string;
  fit_seconds: number;
  prediction_seconds: number;
  metrics: Record<string, unknown>;
  details: {
    inference_supported?: boolean;
    feature_importance?: Record<string, number>;
    history?: Record<string, number[]>;
    actual_predicted?: [number, number][];
    parameters?: Record<string, unknown>;
  };
};

export const datasetLabel: Record<string, string> = {
  shopping_snapshot: "Shopping snapshot",
  online_retail_ii: "Online Retail II",
  womens_clothing_reviews: "Apparel reviews",
};
