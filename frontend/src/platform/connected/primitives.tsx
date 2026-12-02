"use client";
import { ReactNode } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Check, LoaderCircle, X } from "lucide-react";
import type { FormControllerProps } from "@/lib/forms";
export function PlatformDialog({ open, title, children, onClose, wide = false }: {
  open: boolean;
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  return <Dialog.Root open={open} onOpenChange={next => {
    if (!next)
      onClose();
  }}>

    <Dialog.Portal>

      <Dialog.Overlay className="modal-backdrop" />

      <Dialog.Content className={`modal radix-modal-content ${wide ? "modal-wide" : ""}`} aria-describedby={undefined}>

        <div className="modal-heading">

          <Dialog.Title>

            {title}

          </Dialog.Title>

          <Dialog.Close asChild>

            <button className="button button-ghost" aria-label="Close dialog">

              <X size={20} />

            </button>

          </Dialog.Close>

        </div>

        {children}

      </Dialog.Content>

    </Dialog.Portal>

  </Dialog.Root>;
}
export function FormController({ fields, onSubmit, submitLabel, busy = false, initial = {} }: FormControllerProps) {
  const schema = z.record(z.string(), z.string()).superRefine((values, context) => {
    for (const field of fields) {
      if (field.required && !values[field.name]?.trim())
        context.addIssue({
          code: "custom", path: [field.name], message: `${field.label} is required.`
        });
    }
  });
  const { register, handleSubmit, formState: { errors } } = useForm<Record<string, string>>({
    resolver: zodResolver(schema),
    defaultValues: Object.fromEntries(fields.map(field => [field.name, initial[field.name] ?? field.defaultValue ?? ""])),
  });
  return <form className="record-form" onSubmit={handleSubmit(onSubmit)}>

    {fields.map(field => <label className="form-field" key={field.name}>

      <span>

        {field.label}

        {field.required && <span aria-hidden="true" className="required-mark">

          {" *"}

        </span>}

      </span>

      {field.type === "textarea" ? <textarea {...register(field.name)} required={field.required} rows={4} placeholder={field.placeholder} />
        : field.type === "select" ? <select {...register(field.name)} required={field.required}>

          {field.options?.map(option => <option key={option.value} value={option.value}>

            {option.label}

          </option>)}

        </select>
          : <input {...register(field.name)} type={field.type || "text"} required={field.required} min={field.min} step={field.step || "any"} placeholder={field.placeholder} autoComplete={field.type === "password" ? "new-password" : undefined} />}

      {field.help && <small>

        {field.help}

      </small>}

      {errors[field.name] && <small role="alert" className="text-coral">

        {String(errors[field.name]?.message)}

      </small>}

    </label>)}

    <button type="submit" className="button button-primary" disabled={busy}>

      {busy ? <LoaderCircle size={16} className="spin" />
        : <Check size={16} />}

      {busy ? "Saving…" : submitLabel}

    </button>

  </form>;
}
