import { useEffect, useRef } from 'react';
import Button from '../../../components/ui/Button';

export function InvoiceCell({ editor, rowKey, name, label, type = 'text', children }) {
  if (editor.draft?.rowKey !== rowKey) return children;
  return (
    <input
      aria-label={label}
      type={type}
      min={type === 'number' ? 0 : undefined}
      step={type === 'number' ? 'any' : undefined}
      maxLength={name === 'remarks' ? undefined : 100}
      value={editor.draft.values[name] ?? ''}
      disabled={editor.save.isPending}
      onChange={event => editor.change(name, event.target.value)}
      className="w-36 rounded border border-gray-300 bg-white px-2 py-1 text-xs focus:ring-2 focus:ring-primary-500"
    />
  );
}

export function InvoiceEditActions({ editor }) {
  return (
    <span className="inline-flex gap-1">
      <Button size="sm" onClick={() => editor.save.mutate()} isLoading={editor.save.isPending}>Save</Button>
      <Button size="sm" variant="secondary" onClick={editor.cancel} isDisabled={editor.save.isPending}>Cancel</Button>
    </span>
  );
}

export function InvoiceRemarkDialog({ remarkEditor }) {
  const remarkDialogRef = useRef(null);
  const isOpen = !!remarkEditor.draft;
  useEffect(() => {
    const dialog = remarkDialogRef.current;
    if (isOpen && dialog && !dialog.open) dialog.showModal();
  }, [isOpen]);
  if (!isOpen) return null;
  return (
  <dialog
    ref={remarkDialogRef}
    aria-labelledby="invoice-remark-title"
    className="m-auto w-[calc(100%-2rem)] max-w-md rounded-xl border border-gray-200 bg-white p-5 shadow-xl backdrop:bg-black/40"
    onCancel={(event) => {
      event.preventDefault();
      if (!remarkEditor.save.isPending) remarkEditor.cancel();
    }}
  >
    <form className="space-y-4" onSubmit={(event) => {
      event.preventDefault();
      if (!remarkEditor.save.isPending) remarkEditor.save.mutate();
    }}>
      <h2 id="invoice-remark-title" className="font-semibold text-gray-900">Invoice Remark</h2>
      <textarea
        autoFocus
        aria-labelledby="invoice-remark-title"
        rows={5}
        className={`w-full rounded-lg border border-gray-200 px-3 py-2 text-sm resize-y focus:ring-2 focus:ring-primary-500`}
        value={remarkEditor.draft.values.remarks ?? ''}
        disabled={remarkEditor.save.isPending}
        onChange={(event) => remarkEditor.change('remarks', event.target.value)}
      />
      {remarkEditor.save.error && (
        <p role="alert" className="text-sm text-red-600">
          {remarkEditor.save.error.response?.data?.message || remarkEditor.save.error.message}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" isDisabled={remarkEditor.save.isPending} onClick={remarkEditor.cancel}>Cancel</Button>
        <Button type="submit" isLoading={remarkEditor.save.isPending}>Save Remark</Button>
      </div>
    </form>
  </dialog>
  );
}
