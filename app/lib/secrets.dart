// Copyright (c) 2026 刘晨宇 <https://github.com/klwy9768/stories>
// SPDX-License-Identifier: MIT
/// 客户端访问令牌：通过编译参数注入，避免把真实令牌写进源码/提交到 git。
/// 构建示例：flutter build apk --release --dart-define=API_BASE=https://example.com --dart-define=STORIES_APP_TOKEN=<你的令牌>
/// 注意：APK 内的令牌仍可被提取，请只向受信任设备分发自用安装包。
const String kAppToken = String.fromEnvironment('STORIES_APP_TOKEN', defaultValue: '');

/// 旧令牌（令牌轮换时用于识别老设备，可留空）
const String kOldToken = String.fromEnvironment('STORIES_OLD_TOKEN', defaultValue: '');

String appToken = kAppToken;
