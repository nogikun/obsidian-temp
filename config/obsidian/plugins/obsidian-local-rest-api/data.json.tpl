{
  "$comment": [
    "apiKey が空文字のときはセットアップ時にキーごと削除され、プラグインが初回起動時に自動生成する。",
    "crypto（自己署名証明書・秘密鍵）はここには置かない。プラグインが端末ごとに生成する。"
  ],
  "port": 27124,
  "insecurePort": 27123,
  "enableInsecureServer": false,
  "apiKey": "${OBSIDIAN_REST_API_KEY}"
}
