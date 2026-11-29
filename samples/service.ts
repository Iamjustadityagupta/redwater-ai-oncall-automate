// Synthetic source evidence only; never executed by this starter.
export async function inventoryStatus(baseUrl: string) {
  const response = await fetch(`${baseUrl}/health`);
  if (!response.ok) throw new Error(`inventory failed: ${response.status}`);
  return response.json();
}
