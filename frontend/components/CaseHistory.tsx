"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/lib/i18n";
import {
  ApiError,
  CaseListItem,
  CaseResponse,
  deleteDentalCase,
  getDentalCase,
} from "@/lib/api";
import { CaseResultCard } from "@/components/CaseResultCard";
import { UrgencyBadge } from "@/components/UrgencyBadge";

type Props = {
  items: CaseListItem[];
  loading?: boolean;
  onDeleted?: () => void;
};

export function CaseHistory({ items, loading, onDeleted }: Props) {
  const { t, locale } = useI18n();
  const fa = locale === "fa";
  const [list, setList] = useState<CaseListItem[]>(items);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [detail, setDetail] = useState<CaseResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    setList(items);
  }, [items]);

  function itemId(c: CaseListItem): string {
    return String((c as any).case_id || (c as any).id || "");
  }

  async function openCase(id: string) {
    if (!id) return;
    if (openId === id) {
      setOpenId(null);
      setDetail(null);
      return;
    }
    setOpenId(id);
    setDetail(null);
    setDetailLoading(true);
    setErr(null);
    try {
      const data = await getDentalCase(id);
      setDetail(data);
    } catch (e) {
      console.error("getDentalCase failed", e);
      setErr(
        e instanceof ApiError
          ? typeof e.detail === "string" && e.detail && e.detail !== "case_fetch_failed"
            ? e.detail
            : t("errors.generic")
          : t("errors.generic")
      );
      setOpenId(null);
    } finally {
      setDetailLoading(false);
    }
  }

  async function confirmDelete() {
    if (!pendingId) return;
    const id = pendingId;
    setBusyId(id);
    setErr(null);
    try {
      await deleteDentalCase(id);
      setPendingId(null);
      // Instant UI update — remove from local list without waiting for parent refetch
      setList((prev) =>
        prev.filter((c) => String((c as any).case_id || (c as any).id || "") !== id)
      );
      if (openId === id) {
        setOpenId(null);
        setDetail(null);
      }
      onDeleted?.();
    } catch (e) {
      setErr(
        e instanceof ApiError
          ? typeof e.detail === "string"
            ? e.detail
            : t("errors.generic")
          : t("errors.generic")
      );
    } finally {
      setBusyId(null);
    }
  }

  if (loading) return <p className="text-xs text-mist">…</p>;
  if (!list.length) {
    return (
      <p className="text-xs text-accent-dim">
        {fa ? "هنوز پرونده‌ای ثبت نشده است." : "No cases yet."}
      </p>
    );
  }

  return (
    <div className="space-y-3">
      {err && <p className="text-xs text-urgency-emergency">{err}</p>}
      <ul className="space-y-2">
        {list.map((c) => {
          const id = itemId(c);
          const isOpen = openId === id;
          return (
            <li key={id} className="rounded-xl border border-line bg-ink/30">
              <div className="flex items-start justify-between gap-2 px-3 py-2">
                <button
                  type="button"
                  onClick={() => openCase(id)}
                  className="min-w-0 flex-1 text-left"
                >
                  <p className="truncate text-xs text-snow">
                    {(c as any).condition_probable ||
                      (c as any).input_preview ||
                      id}
                  </p>
                  <p className="mt-0.5 text-[10px] text-accent-dim">
                    {(c as any).created_at
                      ? new Date((c as any).created_at).toLocaleString(
                          fa ? "fa-IR" : "en-GB"
                        )
                      : ""}
                    {(c as any).urgency ? ` · ${(c as any).urgency}` : ""}
                    {" · "}
                    <span className="text-violet-300">
                      {isOpen
                        ? fa
                          ? "بستن"
                          : "Close"
                        : fa
                          ? "مشاهده نتیجه"
                          : "View result"}
                    </span>
                  </p>
                </button>
                <div className="flex shrink-0 items-center gap-2">
                  {(c as any).urgency && (
                    <UrgencyBadge level={(c as any).urgency} />
                  )}
                  <button
                    type="button"
                    disabled={!id || busyId === id}
                    onClick={() => setPendingId(id)}
                    className="rounded-full border border-line px-2 py-0.5 text-[10px] text-mist hover:text-urgency-emergency"
                  >
                    {fa ? "حذف" : "Delete"}
                  </button>
                </div>
              </div>
              {isOpen && (
                <div className="border-t border-line px-3 py-3">
                  {detailLoading && (
                    <p className="text-xs text-mist">
                      {fa ? "در حال بارگذاری…" : "Loading…"}
                    </p>
                  )}
                  {!detailLoading && detail?.result && (
                    <CaseResultCard
                      result={detail.result as any}
                      caseId={detail.case_id}
                    />
                  )}
                  {!detailLoading && detail && !detail.result && (
                    <p className="text-xs text-mist">
                      {fa
                        ? "نتیجه‌ای برای این پرونده ذخیره نشده است."
                        : "No stored result for this case."}
                    </p>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ul>

      {pendingId && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm">
          <div className="w-full max-w-sm rounded-2xl border border-line bg-void p-5 shadow-card">
            <p className="text-sm font-medium text-snow">
              {fa ? "حذف این پرونده؟" : "Delete this case?"}
            </p>
            <p className="mt-2 text-xs leading-relaxed text-mist">
              {fa
                ? "این مورد از تاریخچه شما پاک می‌شود و برنمی‌گردد."
                : "This item will be removed from your history permanently."}
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                disabled={!!busyId}
                onClick={() => setPendingId(null)}
                className="rounded-full border border-line px-4 py-1.5 text-xs text-mist"
              >
                {fa ? "انصراف" : "Cancel"}
              </button>
              <button
                type="button"
                disabled={!!busyId}
                onClick={confirmDelete}
                className="rounded-full bg-urgency-emergency px-4 py-1.5 text-xs text-white"
              >
                {busyId ? "…" : fa ? "حذف" : "Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
