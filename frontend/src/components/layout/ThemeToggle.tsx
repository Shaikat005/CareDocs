import { Moon, Sun } from "lucide-react"

import { Button } from "@/components/ui/button.tsx"
import { useTheme, type ThemeChoice } from "@/lib/theme.tsx"

const order: ThemeChoice[] = ["light", "dark", "system"]

const labels: Record<ThemeChoice, string> = {
  light: "Light theme",
  dark: "Dark theme",
  system: "Match system theme",
}

export function ThemeToggle() {
  const { choice, setChoice } = useTheme()
  const next = order[(order.indexOf(choice) + 1) % order.length] ?? "system"

  return (
    <Button
      type="button"
      variant="outline"
      size="icon"
      aria-label={`${labels[choice]}. Switch theme.`}
      title={labels[choice]}
      onClick={() => setChoice(next)}
    >
      {choice === "dark" ? (
        <Moon aria-hidden="true" />
      ) : (
        <Sun aria-hidden="true" />
      )}
    </Button>
  )
}
