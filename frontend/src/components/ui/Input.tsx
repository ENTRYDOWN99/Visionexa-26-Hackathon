import {
  forwardRef,
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";

interface FieldProps {
  label?: string;
  hint?: string;
  error?: string;
  required?: boolean;
  htmlFor?: string;
  children: ReactNode;
  className?: string;
}

export function Field({ label, hint, error, required, htmlFor, children, className = "" }: FieldProps) {
  return (
    <div className={`min-w-0 ${className}`}>
      {label && (
        <label htmlFor={htmlFor} className="mb-1.5 block text-sm font-medium text-[#0F172A]">
          {label}
          {required && <span className="ml-0.5 text-[#DC2626]" aria-hidden="true">*</span>}
        </label>
      )}
      {children}
      {error ? (
        <p role="alert" className="mt-1 text-xs font-medium text-[#DC2626]">
          {error}
        </p>
      ) : (
        hint && <p className="mt-1 text-xs text-[#64748B]">{hint}</p>
      )}
    </div>
  );
}

const CONTROL_BASE =
  "w-full rounded-lg border bg-white text-sm text-[#0F172A] placeholder:text-[#94A3B8] transition-colors disabled:bg-slate-100 disabled:text-[#64748B] disabled:cursor-not-allowed";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  error?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ label, hint, error, id, required, className = "", ...rest }, ref) => {
    const autoId = useId();
    const inputId = id ?? autoId;
    return (
      <Field label={label} hint={hint} error={error} required={required} htmlFor={inputId}>
        <input
          ref={ref}
          id={inputId}
          required={required}
          aria-invalid={Boolean(error)}
          className={`${CONTROL_BASE} min-h-[44px] px-3 py-2 ${
            error ? "border-[#DC2626] focus:border-[#DC2626]" : "border-[#CBD5E1] focus:border-[#0F766E]"
          } ${className}`}
          {...rest}
        />
      </Field>
    );
  },
);
Input.displayName = "Input";

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  hint?: string;
  error?: string;
}

export const Select = forwardRef<HTMLSelectElement, SelectProps>(
  ({ label, hint, error, id, required, className = "", children, ...rest }, ref) => {
    const autoId = useId();
    const selectId = id ?? autoId;
    return (
      <Field label={label} hint={hint} error={error} required={required} htmlFor={selectId}>
        <select
          ref={ref}
          id={selectId}
          required={required}
          aria-invalid={Boolean(error)}
          className={`${CONTROL_BASE} min-h-[44px] px-3 py-2 ${
            error ? "border-[#DC2626]" : "border-[#CBD5E1] focus:border-[#0F766E]"
          } ${className}`}
          {...rest}
        >
          {children}
        </select>
      </Field>
    );
  },
);
Select.displayName = "Select";

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  hint?: string;
  error?: string;
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ label, hint, error, id, required, className = "", rows = 3, ...rest }, ref) => {
    const autoId = useId();
    const taId = id ?? autoId;
    return (
      <Field label={label} hint={hint} error={error} required={required} htmlFor={taId}>
        <textarea
          ref={ref}
          id={taId}
          rows={rows}
          required={required}
          aria-invalid={Boolean(error)}
          className={`${CONTROL_BASE} px-3 py-2.5 leading-relaxed ${
            error ? "border-[#DC2626]" : "border-[#CBD5E1] focus:border-[#0F766E]"
          } ${className}`}
          {...rest}
        />
      </Field>
    );
  },
);
Textarea.displayName = "Textarea";
