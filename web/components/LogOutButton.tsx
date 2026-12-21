"use client";
import { LogOut } from "lucide-react";
import { useApp } from "@/lib/store";

export default function LogOutButton() {
  const { logOut } = useApp();
  return <button onClick={logOut}><LogOut aria-hidden="true" />Log out</button>;
}
