"""Build the DWSIM-03 reference flowsheet with the DWSIM Fluent API.

    python build.py <output.dwxmz>      (needs pythonnet + $DWSIM_BIN)
"""

import os
import sys

from pythonnet import load

load("coreclr")
import clr  # noqa: E402

sys.path.append(os.environ.get("DWSIM_BIN", "/opt/dwsim"))
clr.AddReference("DWSIM.Automation.FluentAPI")
from DWSIM.Automation.FluentAPI import Flowsheet, PropertyPackages, Q  # noqa: E402


def build(out):
	fs = Flowsheet.Create("DWSIM-03").WithCompounds(["Ethanol", "Water"]).WithPropertyPackage(PropertyPackages.NRTL)
	feed = fs.AddMaterialStream("Feed").At(Q.Celsius(84.0), Q.Atm(1.0))
	feed.SetCompoundMolarFlow("Ethanol", 40.0 / 3.6).SetCompoundMolarFlow("Water", 60.0 / 3.6)  # mol/s
	vap = fs.AddMaterialStream("Vapour")
	liq = fs.AddMaterialStream("Liquid")
	fs.AddSeparator("V-100").ConnectFeed(feed, 0).ConnectProduct(vap, 0).ConnectProduct(liq, 1)
	fs.AutoLayout()
	errors = list(fs.TrySolve())
	assert not errors, errors
	fs.Save(out, True)
	vf = vap.MolarFlowMolPerSecond / feed.MolarFlowMolPerSecond
	print(f"VF = {vf:.5f}, y_EtOH = {vap.OverallMoleFraction('Ethanol'):.5f}, x_EtOH = {liq.OverallMoleFraction('Ethanol'):.5f}")


if __name__ == "__main__":
	build(sys.argv[1])
	os._exit(0)
