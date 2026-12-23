<script lang="ts">
  // Your voice: samples of your own writing, so letters sound like you. Saved to data/voice/.
  import { api } from "../../lib/engine";
  import type { SetupState } from "../../lib/setup";
  import Button from "../../components/ui/Button.svelte";
  import Field from "../../components/ui/Field.svelte";
  import Notice from "../../components/ui/Notice.svelte";

  let { files = [], onsaved }: { files?: string[]; onsaved: (s: SetupState) => void } = $props();
  let name = $state("");
  let text = $state("");
  let busy = $state(false);
  let msg = $state("");
  let problem = $state("");

  async function save() {
    busy = true;
    msg = problem = "";
    try {
      const s = await api<SetupState>("/api/setup/voice", { method: "POST", body: JSON.stringify({ name, text }) });
      msg = `Saved as data/voice/${s.saved}.`;
      name = text = "";
      onsaved(s);
    } catch (e) {
      problem = (e as Error).message;
    }
    busy = false;
  }
</script>

<p>Paste something you wrote yourself: a cover letter, an email to a colleague, a post. Letters copy its tone, not its content.</p>

{#if files.length}
  <p class="small">Saved so far: {files.join(", ")}</p>
{/if}

<Field label="What is it?"><input bind:value={name} placeholder="e.g. cover letter 2024" /></Field>
<Field label="The text" puffie="A few paragraphs you wrote. I copy the tone, never the content."
       hint={text.trim().length < 200 ? `A few paragraphs, please (${text.trim().length} of 200 characters).` : "Good length."}>
  <textarea bind:value={text} rows="10"></textarea>
</Field>
<div><Button disabled={busy || text.trim().length < 200} onclick={save}>Add this sample</Button></div>
{#if msg}<Notice tone="good" role="status"><p>{msg}</p></Notice>{/if}
{#if problem}<Notice tone="needs" role="alert"><p>{problem}</p></Notice>{/if}
