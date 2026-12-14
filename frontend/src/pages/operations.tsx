import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Upload } from "lucide-react";
import { datasetLabel, request, useApi, type Model, type Row } from "../api";
import { Bars, Button, Lines, Panel, Points, Query, Status, Table, Title, human, num } from "../components";

type Group = { category: string; dataset_id: string; split: string; models: Model[] };
const groupId = (group: Group) => `${group.category}/${group.dataset_id}/${group.split}`;

export function ModelLab() {
  const comparison = useApi<Group[]>("/models/comparison");
  const [selection, setSelection] = useState("");
  const [candidate, setCandidate] = useState("");
  return <>
    <Title title="Model laboratory" subtitle="Compare experiments with a shared dataset release and evaluation split." />
    <Query result={comparison}>{groups => {
      const group = groups.find(item => groupId(item) === selection) ?? groups.find(item => item.category === "spending") ?? groups[0];
      if (!group) return <Status message="Trained models appear here after an offline training run." />;
      const model = group.models.find(item => item.id === candidate) ?? group.models[0];
      const primary = ({ spending: "mae", churn: "pr_auc", sentiment: "f1", segments: "silhouette", rfm: "silhouette", anomalies: "flagged", topics: "reconstruction_error" })[group.category] ?? "accuracy";
      const metrics = [...new Set(group.models.flatMap(item => Object.entries(item.metrics)
        .filter(([, value]) => typeof value === "number").map(([name]) => name)))].slice(0, 9);
      const rows = group.models.map(item => ({
        algorithm: human(item.algorithm), version: item.version, fit: item.fit_seconds.toFixed(2),
        ...Object.fromEntries(metrics.map(key => [key, typeof item.metrics[key] === "number"
          ? (item.metrics[key] as number).toFixed(4) : "—"])),
      }));
      return <>
        <Panel title="Experiment comparison" subtitle={`${datasetLabel[group.dataset_id]} · split ${group.split}`}
          action={<select aria-label="Model task" value={groupId(group)} onChange={event => { setSelection(event.target.value); setCandidate(""); }}>
            {groups.map(item => <option key={groupId(item)} value={groupId(item)}>{human(item.category)} · {datasetLabel[item.dataset_id]}</option>)}
          </select>}>
          <Table rows={rows} columns={[
            { key: "algorithm", label: "Algorithm" },
            ...metrics.map(key => ({ key, label: human(key).toUpperCase() })),
            { key: "fit", label: "Fit (s)" }, { key: "version", label: "Version" },
          ]} />
          <Bars data={group.models.filter(item => typeof item.metrics[primary] === "number").map(item => ({
            name: human(item.algorithm), score: Number(item.metrics[primary]),
          }))} value="score" format={value => Number(value.toFixed(3)).toString()} />
        </Panel>
        <Panel title="Model diagnostics" subtitle={`Trained ${new Date(model.trained_at).toLocaleString()}`}
          action={<select aria-label="Model diagnostics candidate" value={model.id} onChange={event => setCandidate(event.target.value)}>
            {group.models.map(item => <option key={item.id} value={item.id}>{human(item.algorithm)}</option>)}
          </select>}>
          <Diagnostics model={model} />
        </Panel>
      </>;
    }}</Query>
  </>;
}

function Diagnostics({ model }: { model: Model }) {
  const confusion = model.metrics.confusion_matrix as number[][] | undefined;
  const labels = model.metrics.labels as string[] | undefined;
  const history = model.details.history;
  const importance = model.details.feature_importance;
  const pairs = model.details.actual_predicted;
  const roc = model.metrics.roc_curve as [number, number][] | undefined;
  const pr = model.metrics.precision_recall_curve as [number, number][] | undefined;
  return <>
    {confusion && labels && <details open><summary>Confusion matrix</summary><Table rows={confusion.map((row, index) => ({
      actual: String(labels[index]), ...Object.fromEntries(row.map((value, i) => [`pred-${i}`, value])),
    }))} columns={[{ key: "actual", label: "Actual" }, ...labels.map((label, index) => ({ key: `pred-${index}`, label: `Predicted ${label}` }))]} /></details>}
    {pairs && <details><summary>Actual vs. predicted purchase value</summary>
      <Points data={pairs.map(([x, y]) => ({ x, y }))} xName="Actual USD" yName="Predicted USD" />
      <Points data={pairs.map(([x, prediction]) => ({ x, y: x - prediction }))} xName="Actual USD" yName="Residual USD" />
    </details>}
    {roc && pr && <details><summary>ROC and precision–recall curves</summary>
      <div className="detail-grid">
        <div><h3>Receiver operating characteristic</h3><Points data={roc.map(([x, y]) => ({ x, y }))} xName="False-positive rate" yName="True-positive rate" /></div>
        <div><h3>Precision–recall</h3><Points data={pr.map(([x, y]) => ({ x, y }))} xName="Recall" yName="Precision" /></div>
      </div>
    </details>}
    {history?.loss && <details open><summary>Training and validation loss</summary>
      <Lines data={history.loss.map((loss, index) => ({ epoch: index + 1, loss, val_loss: history.val_loss[index] }))}
        keys={["loss", "val_loss"]} x="epoch" />
    </details>}
    {importance && <details><summary>Permutation feature importance</summary><Table
      rows={Object.entries(importance).sort((a, b) => b[1] - a[1]).map(([key, value]) => ({ key: human(key), value: value.toFixed(5) }))}
      columns={[{ key: "key", label: "Feature" }, { key: "value", label: "Importance" }]} /></details>}
    <details><summary>Hyperparameters and timing</summary>
      <p>Fit {model.fit_seconds.toFixed(2)} sec · Held-out prediction batch {model.prediction_seconds.toFixed(4)} sec</p>
      <pre>{JSON.stringify(model.details.parameters ?? {}, null, 2)}</pre>
    </details>
  </>;
}

type Quality = {
  dataset_id: string; source: string; rows: number; columns: number; processed_rows: number;
  missing_by_column: Record<string, { count: number; percentage?: number }>; invalid_rows: number;
  exact_duplicate_rows: number; raw_sha256: string; processed_at: string; schema: string[]; limitations: string[];
};
type Capabilities = { admin_enabled: boolean; datasets: Record<string, { available: boolean; source: string }>; modules: Record<string, boolean> };

export function DataManagement() {
  const quality = useApi<Quality[]>("/data/quality");
  const history = useApi<Quality[]>("/data/history");
  const capabilities = useApi<Capabilities>("/capabilities");
  const client = useQueryClient();
  const upload = useMutation({
    mutationFn: ({ file, key }: { file: File; key: string }) => {
      const body = new FormData();
      body.set("file", file);
      return request<Quality>("/data/upload", { method: "POST", body, headers: { "X-Admin-Key": key } });
    },
    onSuccess: async () => {
      await client.invalidateQueries();
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const file = fields.get("file");
    const key = fields.get("key");
    if (file instanceof File && typeof key === "string") upload.mutate({ file, key });
  }
  return <>
    <Title title="Data management" subtitle="Inspect source provenance, data quality, and active dataset capabilities." />
    <Panel title="Dataset catalog">
      <Query result={capabilities}>{data => <div className="source-grid">
        {Object.entries(data.datasets).map(([key, item]) => <div className="source-card" key={key}>
          <span className={`source-state ${item.available ? "ready" : ""}`}>{item.available ? "Available" : "Pending ingestion"}</span>
          <h3>{datasetLabel[key]}</h3><a className="text-link" href={item.source} target="_blank" rel="noreferrer">Source <ArrowUpRight size={15} /></a>
        </div>)}
      </div>}</Query>
    </Panel>
    <Panel title="Dataset quality">
      <Query result={quality}>{data => data.length ? data.map(item => <details key={item.dataset_id} open={item.dataset_id === "shopping_snapshot"}>
        <summary><span>{datasetLabel[item.dataset_id]}</span><span className="tag">{num(item.processed_rows)} processed rows</span></summary>
        <p>{num(item.rows)} raw rows · {item.columns} columns · {num(item.invalid_rows)} invalid · {num(item.exact_duplicate_rows)} duplicates</p>
        <p className="schema-list">{item.schema.join(" · ")}</p>
        <Table rows={Object.entries(item.missing_by_column).filter(([, stats]) => stats.count > 0).map(([name, stats]) => ({ name, count: stats.count }))}
          columns={[{ key: "name", label: "Column with missing values" }, { key: "count", label: "Missing" }]} />
        <ul>{item.limitations.map(note => <li key={note}>{note}</li>)}</ul>
      </details>) : <p className="empty">Ingest a dataset to see quality measurements.</p>}</Query>
    </Panel>
    <Panel title="Processing history">
      <Query result={history}>{data => <Table rows={data.map(item => ({
        name: datasetLabel[item.dataset_id], hash: item.raw_sha256.slice(0, 16), rows: item.processed_rows,
        processed: new Date(item.processed_at).toLocaleString(),
      })) as Row[]} columns={[
        { key: "name", label: "Dataset" }, { key: "hash", label: "SHA-256 prefix" },
        { key: "rows", label: "Processed rows", render: value => num(Number(value)) }, { key: "processed", label: "Processed at" },
      ]} />}</Query>
    </Panel>
    <Panel title="Upload a shopping snapshot" subtitle="Compatible shopping snapshot CSV · maximum 5 MB">
      {capabilities.data?.admin_enabled ? <form className="predict-form" onSubmit={submit}>
        <label>CSV file<input type="file" accept=".csv,text/csv" name="file" required /></label>
        <label>Administrative key<input type="password" name="key" autoComplete="off" required /></label>
        <div className="form-actions"><Button type="submit" disabled={upload.isPending}><Upload size={15} /> {upload.isPending ? "Processing…" : "Upload and process"}</Button></div>
      </form> : <p className="empty">Set an administrative key on the server to enable uploads.</p>}
      {upload.isError && <Status message={upload.error.message} />}
      {upload.isSuccess && <div className="prediction" role="status">{num(upload.data.processed_rows)} records processed.</div>}
    </Panel>
  </>;
}
