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
  collapsed?: boolean
}

export function SidebarNav({ onNavigate, collapsed = false }: SidebarNavProps) {
  return (
    <nav aria-label="Primary" className="flex flex-col gap-1">
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          title={collapsed ? item.label : undefined}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-sidebar-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-foreground",
              collapsed && "justify-center px-2",
              isActive &&
                "bg-sidebar-accent text-sidebar-foreground shadow-[inset_3px_0_0_var(--sidebar-primary)]"
            )
          }
        >
          <item.icon className="size-4 shrink-0" aria-hidden="true" />
          <span className={collapsed ? "sr-only" : undefined}>
            {item.label}
          </span>
        </NavLink>
      ))}
    </nav>
  )
}
