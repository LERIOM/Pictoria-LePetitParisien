// Capture d'une page web locale avec WebKit (rendu réel, JavaScript compris).
// Usage : swift capture.swift <url> <sortie.png> <largeur> <hauteur> <attente_s>
import AppKit
import WebKit

let args = CommandLine.arguments
let url = URL(string: args[1])!
let sortie = args[2]
let largeur = Double(args[3])!, hauteur = Double(args[4])!
let attente = Double(args[5])!

final class Delegue: NSObject, WKNavigationDelegate {
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        DispatchQueue.main.asyncAfter(deadline: .now() + attente) {
            let conf = WKSnapshotConfiguration()
            conf.rect = CGRect(x: 0, y: 0, width: largeur, height: hauteur)
            webView.takeSnapshot(with: conf) { image, erreur in
                guard let image = image, let tiff = image.tiffRepresentation,
                      let rep = NSBitmapImageRep(data: tiff),
                      let png = rep.representation(using: .png, properties: [:]) else {
                    print("échec : \(String(describing: erreur))"); exit(1)
                }
                try! png.write(to: URL(fileURLWithPath: sortie))
                print("écrit : \(sortie) \(rep.pixelsWide)x\(rep.pixelsHigh)")
                exit(0)
            }
        }
    }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { print(error); exit(1) }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { print(error); exit(1) }
}

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let fenetre = NSWindow(contentRect: NSRect(x: -10000, y: -10000, width: largeur, height: hauteur),
                       styleMask: [.borderless], backing: .buffered, defer: false)
let vue = WKWebView(frame: NSRect(x: 0, y: 0, width: largeur, height: hauteur), configuration: WKWebViewConfiguration())
let delegue = Delegue()
vue.navigationDelegate = delegue
fenetre.contentView = vue
fenetre.orderBack(nil)
vue.load(URLRequest(url: url))
DispatchQueue.main.asyncAfter(deadline: .now() + 60) { print("délai dépassé"); exit(1) }
app.run()
