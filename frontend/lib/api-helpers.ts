
// Add these functions to frontend/lib/api.ts if missing:

export async function getDentalCase(caseId: string): Promise<CaseResponse> {
  const res = await fetch(`${API_URL}/dental/cases/${caseId}`, {
    headers: { ...authHeaders() },
  });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, "get_case_failed");
  }
  return res.json();
}

export async function deleteDentalCase(caseId: string): Promise<void> {
  const res = await fetch(`${API_URL}/dental/cases/${caseId}`, {
    method: "DELETE",
    headers: { ...authHeaders() },
  });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    // If backend has no DELETE yet, ignore 405
    if (res.status === 405) return;
    throw new ApiError(res.status, "delete_case_failed");
  }
}
