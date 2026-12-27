# Custom AI API (optional) - setup guide for Sam

The app already reads your sentences on your own computer. You do not need this guide.
Use it only if the app says "I cannot do that sentence yet" and you want a smarter reader.

You can turn the custom AI API off at any time. Clear the address and the model name in the
window, then click **Save**. The app keeps working as before.

---

## What it does

- The app sends one short sentence to the AI service, and only when its own rules cannot read it.
- The answer comes back as simple commands. The app's own rules check the answer.
  So the API cannot do anything the app cannot do by itself.
- The API key is saved on this computer only. It is not in your project files.
- No internet? Use Ollama or LM Studio. Both run on your computer and need no key and no account.

---

## Where to start

1. Open the app.
2. Click the **AI edit** tab on the right.
3. Scroll down to **Custom AI API (optional)**.
4. Click **Set up a custom API…**.

In that window:

1. Click **Choose a service**. The app fills the address and the model name for you.
2. Type or paste your API key if the service needs one.
3. Click **Test connection**. Wait a few seconds.
4. If you see a green message with "It is ready", click **Save**.
5. If you see a warning, read the message. It says what to fix.

You can also click **Show setup steps** in that window. It has the same steps.

---

## Option 1: Ollama on this computer (free, offline)

Best for: no account, no key, works without internet.

1. Go to **ollama.com** and install Ollama for Windows. It is free.
2. Open **Command Prompt** (press the Windows key, type `cmd`, press Enter).
3. Type this and press Enter: `ollama pull llama3.1`
   This downloads about 5 GB. Wait for "success".
4. Keep Ollama running. It stays in the notification area near the clock.
5. In the app, choose **Ollama on this computer**.
   Address: `http://localhost:11434/v1`
   Model name: `llama3.1`
   API key: leave empty.
6. Click **Test connection**, then **Save**.

Notes:
- A normal laptop CPU gives an answer in a few seconds for a short sentence.
- A smaller model is faster. Use `ollama list` to see the names you have.
- If the test says "Cannot reach the API", Ollama is not running. Start it and test again.

---

## Option 2: LM Studio on this computer (free, offline)

1. Go to **lmstudio.ai** and install LM Studio.
2. Download a small model in the app, load it, then click **Start server**.
3. In the app, choose **LM Studio on this computer**.
   Address: `http://localhost:1234/v1`
   Model name: copy the name that LM Studio shows on its server tab.
   API key: leave empty.
4. Click **Test connection**, then **Save**.

---

## Option 3: OpenRouter (free models with an account)

Best for: a fast answer and a normal PC.

1. Go to **openrouter.ai** and make a free account.
2. Open the **Keys** page and click **Create key**. Copy the key. Keep it private.
3. In the app, choose **OpenRouter**.
   Address: `https://openrouter.ai/api/v1`
   Model name: `openrouter/free`
   API key: paste your key.
4. Click **Test connection**, then **Save**.

Notes:
- Free model names end with `:free`. You can copy another one from the OpenRouter website.
- The free tier has a daily limit. If the test says "used up for now", wait and try later.
- The app sends only your sentence. It does not send your videos, photos or music.

---

## Option 4: Groq (free tier with an account)

1. Go to **console.groq.com** and make a free account.
2. Open **API Keys**, click **Create API key**, and copy the key.
3. In the app, choose **Groq**.
   Address: `https://api.groq.com/openai/v1`
   Model name: copy a model name from the Groq console. Use a small model.
   API key: paste your key.
4. Click **Test connection**, then **Save**.

---

## Option 5: OpenAI (paid)

1. Go to **platform.openai.com**, make an account and add credit.
2. Make an API key on the **API keys** page. Copy it.
3. In the app, choose **OpenAI**.
   Address: `https://api.openai.com/v1`
   Model name: `gpt-4o-mini`
   API key: paste your key.
4. Click **Test connection**, then **Save**.

This service is not free. Small test sentences cost very little.

---

## Check it inside the app

1. Open the **AI edit** tab.
2. Type a test sentence: `make it 30 seconds`
3. Click **Explain what I will do**. The plan shows what will change.
4. Click **Apply AI edit**. **Ctrl+Z** undoes it.

If the API gave an answer the local rules cannot use, the app says so and changes nothing.

---

## What the messages mean

| Message | What to do |
| --- | --- |
| "The API key was not accepted" | Copy the key again. A local service needs no key: clear the key box. |
| "The address or the model name was not found" | Check the address. It usually ends with `/v1`. Copy the model name exactly. |
| "The API is busy or your free allowance is used up" | Wait a minute, then test again. |
| "The model name is probably wrong" | Copy the exact model name from the service website. |
| "The API did not answer in 20 seconds" | Check the internet. Try again. |
| "Cannot reach the API" | Check the address and the internet. For Ollama or LM Studio, start the program. |
| "not in the usual chat format" | The address is probably wrong. It must be an OpenAI-compatible address that ends with `/v1`. |

Still stuck? Take a photo of the message and send it to your helper.

---

## Privacy and money

- The key stays in a private app folder on this computer. Never put it in a message or a photo.
- The app sends one short sentence (up to 500 letters), not your media.
- Free services limit how many questions you can ask each day.
- Paid services charge for each question. A short sentence costs very little.
- The free local parser and the speech-to-text captions never need an API key.
