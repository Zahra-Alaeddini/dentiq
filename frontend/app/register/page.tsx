"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function RegisterAlias() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/auth?mode=register");
  }, [router]);
  return (
    <div className="flex min-h-screen items-center justify-center bg-void text-mist text-sm">
      …
    </div>
  );
}
