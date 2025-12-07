const fs = require("fs");
const path = require("path");

module.exports = {
  config: {
    name: "antiunsend",
    version: "2.0",
    author: "YourName🔥",
    role: 0,
    shortDescription: "Anti-unsend + backup system",
    longDescription: "Shows deleted messages and saves backups of everything",
    category: "fun",
  },

  onLoad() {
    global.antiUnsend = {};
    global.unsendCache = {};
  },

  // -------- BACKUP FUNCTION --------
  async backupMessage(event) {
    const folder = path.join(__dirname, "backup", event.threadID.toString());
    if (!fs.existsSync(folder)) fs.mkdirSync(folder, { recursive: true });

    const fileName = `${event.messageID}.json`;
    fs.writeFileSync(
      path.join(folder, fileName),
      JSON.stringify(event, null, 2)
    );

    // DOWNLOAD ATTACHMENTS
    if (event.attachments.length > 0) {
      for (let att of event.attachments) {
        const filePath = path.join(folder, `${event.messageID}_${att.filename || "media"}`);
        try {
          const stream = await global.utils.getStreamFromURL(att.url);
          const writer = fs.createWriteStream(filePath);
          stream.pipe(writer);
        } catch (e) {}
      }
    }
  },

  onStart({ event }) {
    if (!global.unsendCache[event.threadID])
      global.unsendCache[event.threadID] = {};

    global.unsendCache[event.threadID][event.messageID] = event;

    // SAVE BACKUP
    this.backupMessage(event);
  },

  onAnyEvent: async function ({ api, event }) {
    if (event.type !== "message_unsend") return;

    const threadID = event.threadID;
    if (!global.antiUnsend[threadID]) return;

    const oldMsg = global.unsendCache[threadID]?.[event.messageID];
    if (!oldMsg) return;

    api.sendMessage(
      "🔥😆 Caught ya trying to hide something!\n" +
      "Here’s your UNSENT message: ↓",
      threadID
    );

    if (oldMsg.body) {
      api.sendMessage("📩 Text: " + oldMsg.body, threadID);
    }

    if (oldMsg.attachments.length > 0) {
      for (const att of oldMsg.attachments) {
        api.sendMessage({
          attachment: att.url ? await global.utils.getStreamFromURL(att.url) : null,
          body: `📎 File (${att.type})`,
        }, threadID);
      }
    }

    api.sendMessage("🗂️ Backup saved ✔", threadID);
  },

  run({ api, event, args }) {
    const id = event.threadID;

    if (args[0] === "on") {
      global.antiUnsend[id] = true;
      api.sendMessage("🟢 Anti-unsend + Backup **ON** 😎💾", id);
    }
    else if (args[0] === "off") {
      global.antiUnsend[id] = false;
      api.sendMessage("🔴 Anti-unsend + Backup **OFF** 😴", id);
    }
    else {
      api.sendMessage("Use: antiunsend on / antiunsend off", id);
    }
  }
};