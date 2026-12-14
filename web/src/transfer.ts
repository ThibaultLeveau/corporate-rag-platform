import { api, Failure, read, type Model, type useRequestKey } from "./client";
import { checksum } from "./import-files";

const concurrency = 3;
const session = "/api/v1/organizations/{org_id}/uploads/{upload_id}";
type Entry = Model["ImportItem"];
type BatchPath = { org_id: string; batch_id: string };

export async function uploadFile(
  batch: BatchPath,
  entry: Entry,
  file: File,
  recover: ReturnType<typeof useRequestKey>,
  paused: () => boolean,
  progress: (receipt: Entry) => void,
) {
  if (file.size !== entry.size) throw new Failure("resume_mismatch");
  const org_id = batch.org_id;
  const target = { ...batch, position: entry.position };
  const slot = entry.upload_id
    ? await read(
        api.GET(session, {
          params: { path: { org_id, upload_id: entry.upload_id } },
        }),
      )
    : await recover("open-" + entry.position, target, (header) =>
        read(
          api.PUT(
            "/api/v1/organizations/{org_id}/imports/{batch_id}/items/{position}/upload",
            { params: { path: target, header } },
          ),
        ),
      );
  const path = { org_id, upload_id: slot.id };
  let latest = 0;
  function received(result: Model["UploadStatus"]) {
    // Concurrent acknowledgements may arrive in the opposite order.
    if (result.received_bytes < latest) return;
    latest = result.received_bytes;
    progress({
      ...entry,
      upload_id: slot.id,
      received_bytes: latest,
      state: result.verified ? "staged" : "waiting",
    });
  }
  received(slot);
  if (slot.verified) return;
  async function send(part: number) {
    const from = (part - 1) * slot.part_size;
    const body = file.slice(
      from,
      from + slot.part_size,
      "application/octet-stream",
    );
    const sha256 = await checksum(await body.arrayBuffer());
    if (paused()) return;
    received(
      await read(
        api.PUT(
          "/api/v1/organizations/{org_id}/uploads/{upload_id}/parts/{part}",
          {
            params: {
              path: { ...path, part },
              header: { "X-Part-SHA256": sha256 },
            },
            headers: { "Content-Type": "application/octet-stream" },
            body,
            bodySerializer: (slice) => slice,
          },
        ),
      ),
    );
  }
  for (let i = 0; i < slot.missing.length; i += concurrency) {
    if (paused()) return;
    const replies = await Promise.allSettled(
      slot.missing.slice(i, i + concurrency).map(send),
    );
    for (const result of replies)
      if (result.status === "rejected") throw result.reason;
  }
  if (paused()) return;
  received(
    await recover("seal-" + entry.position, path, (header) =>
      read(
        api.PUT("/api/v1/organizations/{org_id}/uploads/{upload_id}/complete", {
          params: { path, header },
        }),
      ),
    ),
  );
}

export async function discardTransfer(org_id: string, upload_id: string) {
  await read(api.DELETE(session, { params: { path: { org_id, upload_id } } }));
}
