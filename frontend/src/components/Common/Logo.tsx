import { Link } from "@tanstack/react-router"
import { Brain } from "lucide-react"

import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}

export function Logo({
  variant = "full",
  className,
  asLink = true,
}: LogoProps) {
  const word = (
    <span
      className={cn("flex items-center gap-2 font-bold text-lg", className)}
    >
      <Brain className="size-5 text-primary" />
      <span className="group-data-[collapsible=icon]:hidden">FeedbackIQ</span>
    </span>
  )
  const content =
    variant === "icon" ? <Brain className={cn("size-5", className)} /> : word

  if (!asLink) {
    return content
  }

  return <Link to="/">{content}</Link>
}
