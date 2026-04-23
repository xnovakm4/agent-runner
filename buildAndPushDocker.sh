#!/bin/bash
set -e

IMAGE="xnovakm4/agent-runner"

# 1. Extract version from CHANGELOG.md (first versioned section, e.g. ## [1.0.0])
VERSION=$(grep -m 1 -oP '(?<=## \[)\d+\.\d+\.\d+(?=\])' CHANGELOG.md || true)

if [ -z "$VERSION" ]; then
    echo "⚠️  No versioned release found in CHANGELOG.md, using 'latest' only."
    TAG_ARGS="-t $IMAGE:latest"
else
    echo "📦 Detected version: $VERSION"
    TAG_ARGS="-t $IMAGE:$VERSION -t $IMAGE:latest"
fi

# 2. Show Changelog preview
echo ""
echo "📝 Changelog preview:"
if [ -n "$VERSION" ]; then
    grep -A 15 "## \[$VERSION\]" CHANGELOG.md || echo "   (No entry found in CHANGELOG.md)"
else
    grep -A 15 "## \[Unreleased\]" CHANGELOG.md || echo "   (No Unreleased section found)"
fi

echo ""
echo "🏗️  Building and pushing for platforms: linux/amd64, linux/arm64..."
echo "   Image: $IMAGE"
[ -n "$VERSION" ] && echo "   Tags: $VERSION, latest" || echo "   Tag: latest"
echo ""

# 3. Build and push multi-platform image
docker buildx build \
  --no-cache \
  --platform linux/amd64,linux/arm64 \
  $TAG_ARGS \
  --push \
  .

echo ""
echo "✅ Successfully built and pushed $IMAGE!"