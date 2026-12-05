import {
  FileText,
  LayoutDashboard,
  Scale,
  Search,
  Upload,
  BarChart3,
  ClipboardCheck,
} from "lucide-react"
import { NavLink } from "react-router"

import { cn } from "@/lib/utils.ts"

const items = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/documents", label: "Documents", icon: FileText, end: false },
  { to: "/upload", label: "Upload", icon: Upload, end: false },
  { to: "/review", label: "Review", icon: ClipboardCheck, end: false },
  { to: "/reconciliation", label: "Reconciliation", icon: Scale, end: false },
  { to: "/search", label: "Search", icon: Search, end: false },
  { to: "/analytics", label: "Analytics", icon: BarChart3, end: false },
]

type SidebarNavProps = {
  onNavigate?: () => void
}

export function SidebarNav({ onNavigate }: SidebarNavProps) {
  return (
    <nav aria-label="Primary" className="flex flex-col gap-1">
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-white/80 hover:bg-white/10 hover:text-white",
              isActive && "bg-white/10 text-white"
            )
          }
        >
          <item.icon className="size-4" aria-hidden="true" />
          {item.label}
        </NavLink>
      ))}
    </nav>
  )
}
