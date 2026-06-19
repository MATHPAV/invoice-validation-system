import React from "react";

/**
 * Displays extracted invoice data with confidence scores and flagged indicators.
 * Sections: header fields, line items table, summary totals, extraction quality.
 * Actions: [Download JSON] button and [Upload Another] button.
 *
 * @param {object} props.data - The full SUCCESS response from the backend
 * @param {function} props.onSendToValidation - Callback to send data to DB and trigger validation
 * @param {function} props.onUploadAnother - Callback to reset the form
 */
export function Results({ data, onSendToValidation, onUploadAnother }) {
  const { extraction_metadata, header_data, line_items, summary_data, extraction_quality } = data;

  return (
    <div className="space-y-6">
      {/* Overall Confidence & Quality Summary */}
      <OverallConfidence metadata={extraction_metadata} quality={extraction_quality} />

      {/* Header Fields */}
      <Section title="Header Fields">
        <HeaderFields data={header_data} />
      </Section>

      {/* Line Items */}
      {line_items && line_items.length > 0 && (
        <Section title="Line Items">
          <LineItemsTable items={line_items} />
        </Section>
      )}

      {/* Summary Data */}
      <Section title="Summary">
        <SummaryFields data={summary_data} />
      </Section>

      {/* Action Buttons */}
      <div className="flex gap-3 pt-2">
        <button
          onClick={onSendToValidation}
          className="px-4 py-2 bg-green-600 text-white rounded-md hover:bg-green-700 transition-colors text-sm font-medium"
        >
          Send to Validation
        </button>
        <button
          onClick={onUploadAnother}
          className="px-4 py-2 bg-gray-200 text-gray-700 rounded-md hover:bg-gray-300 transition-colors text-sm font-medium"
        >
          Upload Another
        </button>
      </div>
    </div>
  );
}

function OverallConfidence({ metadata, quality }) {
  const confidence = metadata.overall_confidence;
  const colorClass = confidence >= 80
    ? "text-green-700 bg-green-50 border-green-200"
    : confidence >= 60
      ? "text-yellow-700 bg-yellow-50 border-yellow-200"
      : "text-red-700 bg-red-50 border-red-200";

  return (
    <div className={`rounded-lg border p-4 ${colorClass}`}>
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-medium">Overall Confidence</h3>
          <p className="text-2xl font-bold">{confidence}%</p>
        </div>
        <div className="text-right text-sm">
          <p>Fields extracted: {quality.total_fields_extracted}</p>
          <p>Fields flagged: {quality.total_fields_flagged}</p>
          <p className="capitalize">Status: {quality.extraction_status}</p>
        </div>
      </div>
      {quality.notes && quality.notes.length > 0 && (
        <ul className="mt-2 text-xs list-disc list-inside">
          {quality.notes.map((note, i) => (
            <li key={i}>{note}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Section({ title, children }) {
  return (
    <div className="bg-white rounded-lg border border-gray-200 overflow-hidden">
      <div className="px-4 py-3 border-b border-gray-100 bg-gray-50">
        <h3 className="text-sm font-semibold text-gray-700">{title}</h3>
      </div>
      <div className="p-4">{children}</div>
    </div>
  );
}

function HeaderFields({ data }) {
  const fieldLabels = {
    vendor_name: "Vendor Name",
    vendor_code: "Vendor Code",
    invoice_id: "Invoice ID",
    invoice_date: "Invoice Date",
    invoice_amount: "Invoice Amount",
    po_number: "PO Number",
  };

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      {Object.entries(fieldLabels).map(([key, label]) => {
        const field = data[key];
        if (!field) return null;
        return <FieldCard key={key} label={label} field={field} />;
      })}
    </div>
  );
}

function FieldCard({ label, field }) {
  const isFlagged = field.flagged;

  return (
    <div
      className={`p-3 rounded-md border ${
        isFlagged
          ? "border-amber-300 bg-amber-50"
          : "border-gray-200 bg-gray-50"
      }`}
    >
      <div className="flex items-center justify-between mb-1">
        <span className="text-xs font-medium text-gray-500">{label}</span>
        <div className="flex items-center gap-1.5">
          {isFlagged && (
            <span className="text-xs font-medium text-amber-700 bg-amber-100 px-1.5 py-0.5 rounded">
              Low Confidence
            </span>
          )}
          <ConfidenceBadge confidence={field.confidence} />
        </div>
      </div>
      <p className="text-sm font-medium text-gray-900 truncate">
        {field.value != null ? String(field.value) : "—"}
      </p>
    </div>
  );
}

function ConfidenceBadge({ confidence }) {
  const colorClass = confidence >= 80
    ? "text-green-700 bg-green-100"
    : confidence >= 60
      ? "text-yellow-700 bg-yellow-100"
      : "text-red-700 bg-red-100";

  return (
    <span className={`text-xs font-medium px-1.5 py-0.5 rounded ${colorClass}`}>
      {confidence}%
    </span>
  );
}

function SummaryFields({ data }) {
  const fieldLabels = {
    subtotal: "Subtotal",
    tax_amount: "Tax Amount",
    discount_amount: "Discount",
    total_amount: "Total Amount",
  };

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      {Object.entries(fieldLabels).map(([key, label]) => {
        const field = data[key];
        if (!field) return null;
        return <FieldCard key={key} label={label} field={field} />;
      })}
    </div>
  );
}

function LineItemsTable({ items }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-200 text-left">
            <th className="py-2 px-2 font-medium text-gray-600">#</th>
            <th className="py-2 px-2 font-medium text-gray-600">Description</th>
            <th className="py-2 px-2 font-medium text-gray-600">Qty</th>
            <th className="py-2 px-2 font-medium text-gray-600">Unit Price</th>
            <th className="py-2 px-2 font-medium text-gray-600">Line Total</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <LineItemRow key={item.line_number} item={item} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LineItemRow({ item }) {
  return (
    <tr className="border-b border-gray-100 last:border-0">
      <td className="py-2 px-2 text-gray-500">{item.line_number}</td>
      <td className="py-2 px-2">
        <LineItemCell field={item.product_description} />
      </td>
      <td className="py-2 px-2">
        <LineItemCell field={item.quantity} />
      </td>
      <td className="py-2 px-2">
        <LineItemCell field={item.unit_price} />
      </td>
      <td className="py-2 px-2">
        <LineItemCell field={item.line_total} />
      </td>
    </tr>
  );
}

function LineItemCell({ field }) {
  const isFlagged = field.flagged;

  return (
    <div className="flex items-center gap-1.5">
      <span
        className={`${isFlagged ? "text-amber-800 font-medium" : "text-gray-900"}`}
      >
        {field.value != null ? String(field.value) : "—"}
      </span>
      <ConfidenceBadge confidence={field.confidence} />
      {isFlagged && (
        <span className="w-2 h-2 rounded-full bg-amber-400 flex-shrink-0" aria-label="Flagged" />
      )}
    </div>
  );
}

export default Results;
