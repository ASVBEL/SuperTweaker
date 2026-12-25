// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "SuperTweaker",
    platforms: [.macOS(.v13)],
    products: [
        .executable(name: "SuperTweaker", targets: ["SuperTweaker"])
    ],
    targets: [
        .executableTarget(
            name: "SuperTweaker",
            path: "Sources/SuperTweaker"
        )
    ]
)
