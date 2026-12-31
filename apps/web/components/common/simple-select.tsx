"use client";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

export interface SelectOption {
  value: string;
  label: string;
}

const ALL = "__all__";

/**
 * Thin wrapper over the Base UI select for the common "pick one of N" case.
 * An empty string value maps to the optional `allLabel` entry.
 */
export function SimpleSelect({
  value,
  onChange,
  options,
  allLabel,
  placeholder,
  className,
  id,
  disabled,
}: {
  value: string;
  onChange: (value: string) => void;
  options: SelectOption[];
  allLabel?: string;
  placeholder?: string;
  className?: string;
  id?: string;
  disabled?: boolean;
}) {
  const items = [...(allLabel ? [{ value: ALL, label: allLabel }] : []), ...options];
  return (
    <Select
      items={items}
      value={value === "" && allLabel ? ALL : value || null}
      onValueChange={(v) => onChange(!v || v === ALL ? "" : String(v))}
      disabled={disabled}
    >
      <SelectTrigger id={id} className={cn("min-w-36", className)}>
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent>
        {items.map((o) => (
          <SelectItem key={o.value} value={o.value}>
            {o.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
