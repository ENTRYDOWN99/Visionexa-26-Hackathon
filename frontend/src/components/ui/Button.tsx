import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Loader2 } from "lucide-react";

export type ButtonVariant = "primary" | "secondary" | "outline" | "ghost" | "danger" | "navy" | "accent";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  iconLeft?: ReactNode;
  iconRight?: ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-[#0F766E] text-white border border-transparent hover:bg-[#0D5D57] active:bg-[#115E59] shadow-xs",
  navy:
    "bg-[#0F2A33] text-white border border-transparent hover:bg-[#134E4A] active:bg-[#091D24] shadow-xs",
  accent:
    "bg-[#EA580C] text-white border border-transparent hover:bg-[#C2410C] active:bg-[#9A3412] shadow-xs",
  secondary:
    "bg-[#E6F6F4] text-[#0F2A33] border border-[#99F6E4] hover:bg-[#CCFBF1] active:bg-[#99F6E4]",
  outline:
    "bg-white text-[#0F172A] border border-[#CBD5E1] hover:bg-slate-50 active:bg-slate-100",
  ghost:
    "bg-transparent text-[#334155] border border-transparent hover:bg-slate-100 active:bg-slate-200",
  danger:
    "bg-[#DC2626] text-white border border-transparent hover:bg-[#B91C1C] active:bg-[#991B1B] shadow-xs",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "min-h-[38px] px-3 py-1.5 text-xs gap-1.5 sm:min-h-[34px]",
  md: "min-h-[44px] px-4 py-2 text-sm gap-2",
  lg: "min-h-[48px] px-5 py-2.5 text-sm gap-2",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      variant = "primary",
      size = "md",
      loading = false,
      disabled,
      iconLeft,
      iconRight,
      className = "",
      type = "button",
      children,
      ...rest
    },
    ref,
  ) => {
    const isDisabled = disabled || loading;
    return (
      <button
        ref={ref}
        type={type}
        disabled={isDisabled}
        className={`inline-flex shrink-0 items-center justify-center rounded-lg font-medium transition-colors select-none cursor-pointer disabled:cursor-not-allowed disabled:opacity-55 ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
        {...rest}
      >
        {loading ? (
          <Loader2 className="h-4 w-4 animate-spin shrink-0" aria-hidden="true" />
        ) : (
          iconLeft && <span className="shrink-0">{iconLeft}</span>
        )}
        {children && <span className="truncate">{children}</span>}
        {!loading && iconRight && <span className="shrink-0">{iconRight}</span>}
      </button>
    );
  },
);

Button.displayName = "Button";
