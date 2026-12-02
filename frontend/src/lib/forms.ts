export type FormField = {
  name: string;
  label: string;
  placeholder?: string;
  type?: "text" | "textarea" | "number" | "password" | "email" | "select";
  required?: boolean;
  min?: number;
  step?: string;
  options?: {
    label: string;
    value: string;
  }[];
  help?: string;
  defaultValue?: string;
};
export type FormControllerProps = {
  fields: FormField[];
  onSubmit: (values: Record<string, string>) => void;
  submitLabel: string;
  busy?: boolean;
  initial?: Record<string, string>;
};
