//Maya ASCII 2024 scene
//Name: foot_rig_template.ma
//Last modified: Sun, Nov 01, 2026 09:43:51 PM
//Codeset: 949
requires maya "2024";
fileInfo "application" "maya";
fileInfo "product" "Maya 2024";
fileInfo "version" "2024";
fileInfo "cutIdentifier" "202607291313-3616f93589";
fileInfo "osv" "Windows 11 Home v2009 (Build: 26200)";
fileInfo "UUID" "4A614A6F-4D44-CECF-4CDC-B6AC21719C67";
createNode joint -n "root";
	addAttr -ci true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 1 -at "bool";
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".dla" yes;
	setAttr ".bps" -type "matrix" 1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1;
	setAttr ".radi" 2;
createNode joint -n "c_spine01" -p "root";
	addAttr -ci true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 1 -at "bool";
	setAttr ".oc" 1;
	setAttr ".t" -type "double3" -1.2767646312713623 96.145263671875 2.458952557682176 ;
	setAttr ".r" -type "double3" -3.461121423515264e-05 -4.4420080657997794e-06 9.4113757503376677e-06 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".dla" yes;
	setAttr ".jo" -type "double3" 179.99999999999986 6.090831039222576 89.999999999999972 ;
	setAttr ".bps" -type "matrix" 1.6425949445064703e-07 0.99435492846071449 -0.1061050246023264 0
		 0.99999999999980393 -9.9236353134912747e-08 6.1809832102577278e-07 0 6.0407963609065963e-07 -0.10610502460240714 -0.99435492846053597 0
		 -1.2767646312713623 96.145263671875 2.458952557682176 1;
	setAttr ".radi" 1.258185209894334;
createNode joint -n "l_hip" -p "c_spine01";
	addAttr -ci true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 1 -at "bool";
	setAttr ".oc" 2;
	setAttr ".t" -type "double3" -1.2342346499873571 11.124005079269404 0.71132994813449102 ;
	setAttr ".r" -type "double3" -6.7142131839358594 6.7368329706723706 -2.0816056034648041 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".dla" yes;
	setAttr ".jo" -type "double3" 168.18498319023126 -10.093756484085251 171.49396451568407 ;
	setAttr ".bps" -type "matrix" 0.15287981683673255 -0.98546580174887977 -0.074060213255195614 0
		 0.94073618241157297 0.1680775950378893 -0.29455959863494335 0 0.30272627356353915 -0.024638904799468078 0.95275900817815207 0
		 9.8472406749610375 94.842519579230157 1.8826034916238823 1;
	setAttr ".radi" 2;
createNode joint -n "l_knee" -p "l_hip";
	addAttr -ci true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 1 -at "bool";
	setAttr ".oc" 3;
	setAttr ".t" -type "double3" 42.227877486725625 -3.5527136788005009e-15 6.6613381477509392e-16 ;
	setAttr ".r" -type "double3" 2.544713258437357e-15 -4.2920619623070273 10.688569968684133 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".dla" yes;
	setAttr ".jo" -type "double3" 59.893643663201175 11.397136137002052 -1.6106223650562712 ;
	setAttr ".bps" -type "matrix" 0.064064900111564516 -0.96541393671792353 -0.25272835093138418 0
		 0.75217600158052111 -0.11971944608623011 0.64799576917997403 0 -0.65584064468438896 -0.23160998471483882 0.71849138043567162 0
		 16.303030850535627 53.228390435620618 -1.2448021203572901 1;
	setAttr ".radi" 2;
createNode joint -n "l_ankle" -p "l_knee";
	addAttr -ci true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 1 -at "bool";
	setAttr ".oc" 4;
	setAttr ".t" -type "double3" 43.303229943321128 7.9936057773011271e-15 -7.1054273576010019e-15 ;
	setAttr ".r" -type "double3" -6.3952668895101805 1.1277991066068165 -0.5388186129996787 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".dla" yes;
	setAttr ".jo" -type "double3" 14.967482924951511 -31.242625400685867 66.243525572551022 ;
	setAttr ".bps" -type "matrix" 0.2705077679483926 -0.54632780520691893 0.79268624104204677 0
		 -0.004411187508442882 0.82267178286052189 0.5684994978976291 0 -0.96270768611471236 -0.15728021790066876 0.22012915334588051 0
		 19.077247951362615 11.422848743437505 -12.188756013935375 1;
	setAttr ".radi" 0.92567802912215558;
createNode joint -n "l_ball" -p "l_ankle";
	addAttr -ci true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 1 -at "bool";
	setAttr ".oc" 5;
	setAttr ".t" -type "double3" 13.192818760721304 3.1530333899354446e-14 3.5527136788005009e-15 ;
	setAttr ".r" -type "double3" 6.934361974350173 -3.197127833534513 -4.6414826830924047 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".dla" yes;
	setAttr ".jo" -type "double3" -2.7030334285142175 2.8200025534433473 10.20397871855241 ;
	setAttr ".bps" -type "matrix" 0.31249005929862594 -0.38373527867587087 0.86896328963834446 0
		 -0.0074747617441248276 0.91375259799240127 0.40620231116896216 0 -0.94989162054226439 -0.13342947785886544 0.28267027375000142 0
		 22.64600790727301 4.2152450253999962 -1.7309901017501943 1;
	setAttr ".radi" 0.9595640995582907;
createNode joint -n "l_toe" -p "l_ball";
	addAttr -ci true -sn "liw" -ln "lockInfluenceWeights" -min 0 -max 1 -at "bool";
	setAttr ".oc" 6;
	setAttr ".t" -type "double3" 10.162819061236032 -2.6645352591003757e-15 -1.0658141036401503e-14 ;
	setAttr ".r" -type "double3" 43.748178187744784 -117.54822384625876 -54.55271483773145 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".drp" yes;
	setAttr ".jo" -type "double3" 8.1422199845466029e-12 93.776199156829563 23.950549270477801 ;
	setAttr ".bps" -type "matrix" 0.0058268740745245629 0.3636696945144498 0.93150974274576814 0
		 -0.016509871527821213 0.9314335745754948 -0.3635366835625416 0 -0.99984672409357522 -0.013260823703057159 0.011431486082831177 0
		 25.821787838359874 0.31541282080413424 7.1001265817007351 1;
	setAttr ".radi" 0.9595640995582907;
createNode ikEffector -n "effector8" -p "l_ball";
	setAttr ".v" no;
	setAttr ".hd" yes;
createNode ikEffector -n "effector7" -p "l_ankle";
	setAttr ".v" no;
	setAttr ".hd" yes;
createNode ikEffector -n "effector1" -p "l_knee";
	setAttr ".v" no;
	setAttr ".hd" yes;
createNode pointConstraint -n "root_pointConstraint1" -p "root";
	addAttr -dcb 0 -ci true -k true -sn "w0" -ln "rootCtrlW0" -dv 1 -min 0 -at "double";
	setAttr -k on ".nds";
	setAttr -k off ".v";
	setAttr -k off ".tx";
	setAttr -k off ".ty";
	setAttr -k off ".tz";
	setAttr -k off ".rx";
	setAttr -k off ".ry";
	setAttr -k off ".rz";
	setAttr -k off ".sx";
	setAttr -k off ".sy";
	setAttr -k off ".sz";
	setAttr ".erp" yes;
	setAttr -k on ".w0";
createNode transform -n "L_Foot_ctrlGrp";
	setAttr ".rp" -type "double3" 8.1154385850552231 0 -9.1137907869215589 ;
	setAttr ".sp" -type "double3" 8.1154385850552231 0 -9.1137907869215589 ;
createNode transform -n "l_foot_ctrl" -p "L_Foot_ctrlGrp";
	setAttr ".rp" -type "double3" 16.230877170110446 0 -18.227581573843118 ;
	setAttr ".sp" -type "double3" 16.230877170110446 0 -18.227581573843118 ;
createNode nurbsCurve -n "l_foot_ctrlShape" -p "l_foot_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 8 2 no 3
		13 -2 -1 0 1 2 3 4 5 6 7 8 9 10
		11
		23.515750288696569 4.7982373409884682e-17 -19.171328037380359
		15.217397017812308 6.7857323231109134e-17 -23.651304375760432
		9.0749943860783144 4.7982373409884713e-17 -15.301939155178838
		17.059187389032633 1.9663354616187859e-32 -4.1977552413007633
		13.762093664143336 -4.7982373409884694e-17 10.300799569002734
		18.942422814048818 -6.7857323231109146e-17 14.837600630628501
		32.416642025028935 3.5047313053906157e-15 10.868513898197623
		30.502046673817549 -3.6446300679047921e-32 -0.0037379047804009247
		23.515750288696569 4.7982373409884682e-17 -19.171328037380359
		15.217397017812308 6.7857323231109134e-17 -23.651304375760432
		9.0749943860783144 4.7982373409884713e-17 -15.301939155178838
		;
createNode joint -n "L_Rev_CBank" -p "l_foot_ctrl";
	setAttr ".t" -type "double3" 17.250013880640253 0 -0.68474749170912474 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".radi" 0.5;
createNode joint -n "L_Rev_EBank" -p "L_Rev_CBank";
	setAttr ".t" -type "double3" 9.7131096817269018 0 -3.2657929244728194 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".radi" 0.5;
createNode joint -n "L_Rev_Pivot" -p "L_Rev_EBank";
	setAttr ".t" -type "double3" -5.2058748576577294 0 1.7975471226800934 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".radi" 0.96681944644967099;
createNode joint -n "L_Rev_Heel" -p "L_Rev_Pivot";
	setAttr ".t" -type "double3" -3.8438488593016231 0 -12.440715890063712 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".radi" 0.5;
createNode joint -n "L_Rev_Toe" -p "L_Rev_Heel";
	setAttr ".t" -type "double3" 6.8028051629031943 0 21.78307585155293 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".radi" 1.6672797465064022;
createNode joint -n "L_Rev_Ball" -p "L_Rev_Toe";
	setAttr ".t" -type "double3" -3.3458141778373651 4.2152447700500488 -8.9203567202105702 ;
	setAttr ".r" -type "double3" 0 1.2724537323336562 -6.943114153313207 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".radi" 1.1306630458615743;
createNode joint -n "L_Rev_Ankle" -p "L_Rev_Ball";
	setAttr ".t" -type "double3" -3.5687599182128871 7.2076039314270046 -10.457765936851501 ;
	setAttr ".mnrl" -type "double3" -360 -360 -360 ;
	setAttr ".mxrl" -type "double3" 360 360 360 ;
	setAttr ".radi" 0.5;
createNode transform -n "L_Ankle_Ctrl_grp" -p "L_Rev_Ankle";
	setAttr ".t" -type "double3" -18.43464345018829 -13.240441124619416 14.071820176093576 ;
	setAttr ".r" -type "double3" -20.746484542306529 1.2724537323337901 6.9431141533132221 ;
	setAttr ".s" -type "double3" 1 1 0.99999999999999989 ;
createNode transform -n "L_AnkleCtrl" -p "L_Ankle_Ctrl_grp";
	setAttr ".t" -type "double3" 19.389330611170077 14.025011813771277 -10.812832682776291 ;
	setAttr ".s" -type "double3" 0.99999999999999989 1 1 ;
createNode nurbsCurve -n "L_AnkleCtrlShape" -p "L_AnkleCtrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 8 2 no 3
		13 -2 -1 0 1 2 3 4 5 6 7 8 9 10
		11
		0.78361162489122504 0 -0.78361162489122371
		-1.2643170607829324e-16 0 -1.1081941875543877
		-0.78361162489122427 0 -0.78361162489122416
		-1.1081941875543879 0 0
		-0.78361162489122449 0 0.78361162489122371
		-3.3392053635905195e-16 0 1.1081941875543881
		0.78361162489122382 0 0.7836116248912246
		1.1081941875543879 0 8.8817841970012523e-16
		0.78361162489122504 0 -0.78361162489122371
		-1.2643170607829324e-16 0 -1.1081941875543877
		-0.78361162489122427 0 -0.78361162489122416
		;
createNode nurbsCurve -n "L_AnkleCtrlShape1" -p "L_AnkleCtrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 8 2 no 3
		13 -2 -1 0 1 2 3 4 5 6 7 8 9 10
		11
		0.78361162489122504 0.78361162489122194 0
		-1.2643170607829324e-16 1.1081941875543748 0
		-0.78361162489122427 0.78361162489122194 0
		-1.1081941875543879 0 0
		-0.78361162489122449 -0.78361162489122194 0
		-3.3392053635905195e-16 -1.1081941875543748 0
		0.78361162489122382 -0.78361162489122194 0
		1.1081941875543879 0 0
		0.78361162489122504 0.78361162489122194 0
		-1.2643170607829324e-16 1.1081941875543748 0
		-0.78361162489122427 0.78361162489122194 0
		;
createNode nurbsCurve -n "L_AnkleCtrlShape2" -p "L_AnkleCtrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 8 2 no 3
		13 -2 -1 0 1 2 3 4 5 6 7 8 9 10
		11
		1.2601436025374959e-16 0.78361162489122194 -0.78361162489122371
		-6.7857323231109159e-17 0 -1.1081941875543877
		-2.219791070735184e-16 -0.78361162489122194 -0.78361162489122416
		-2.4606854055572997e-16 -1.1081941875543748 0
		-1.2601436025374919e-16 -0.78361162489122194 0.78361162489122371
		6.7857323231108764e-17 0 1.1081941875543881
		2.219791070735184e-16 0.78361162489122194 0.7836116248912246
		2.4606854055573036e-16 1.1081941875543748 8.8817841970012523e-16
		1.2601436025374959e-16 0.78361162489122194 -0.78361162489122371
		-6.7857323231109159e-17 0 -1.1081941875543877
		-2.219791070735184e-16 -0.78361162489122194 -0.78361162489122416
		;
createNode ikHandle -n "L_Ankle_PV" -p "L_AnkleCtrl";
	setAttr ".t" -type "double3" -0.31208265980744088 -2.6021630703337451 -1.3759233311590986 ;
	setAttr ".roc" yes;
createNode poleVectorConstraint -n "L_Leg_PV_poleVectorConstraint1" -p "L_Ankle_PV";
	addAttr -dcb 0 -ci true -k true -sn "w0" -ln "l_leg_ctrlW0" -dv 1 -min 0 -at "double";
	setAttr -k on ".nds";
	setAttr -k off ".v";
	setAttr -k off ".tx";
	setAttr -k off ".ty";
	setAttr -k off ".tz";
	setAttr -k off ".rx";
	setAttr -k off ".ry";
	setAttr -k off ".rz";
	setAttr -k off ".sx";
	setAttr -k off ".sy";
	setAttr -k off ".sz";
	setAttr ".erp" yes;
	setAttr ".rst" -type "double3" 12.970116352195747 -41.252207518197736 10.712837087836631 ;
	setAttr -k on ".w0";
createNode orientConstraint -n "L_AnkleCtrlGrp_orientConstraint1" -p "L_Ankle_Ctrl_grp";
	addAttr -dcb 0 -ci true -k true -sn "w0" -ln "rootW0" -dv 1 -min 0 -at "double";
	setAttr -k on ".nds";
	setAttr -k off ".v";
	setAttr ".t" -type "double3" 19.389330611170077 14.025011813771277 -10.812832682776291 ;
	setAttr -k off ".tx";
	setAttr -k off ".ty";
	setAttr -k off ".tz";
	setAttr -k off ".rx";
	setAttr -k off ".ry";
	setAttr -k off ".rz";
	setAttr ".s" -type "double3" 0.99999999999999989 1 1 ;
	setAttr -k off ".sx";
	setAttr -k off ".sy";
	setAttr -k off ".sz";
	setAttr ".erp" yes;
	setAttr ".lr" -type "double3" -20.746484542306529 1.2724537323337901 6.9431141533132221 ;
	setAttr ".cpim" -type "matrix" 0.99242186946410793 0.12085402889243069 -0.022206681648386024 -0
		 -0.12085402889243127 0.92734820683754537 -0.3541463073020199 0 -0.022206681648382954 0.35414630730202007 0.93492633737343733 -0
		 -18.434643450188283 -13.240441124619412 14.071820176093576 1;
	setAttr -k on ".w0";
createNode ikHandle -n "L_Ball_ik" -p "L_Rev_Ball";
	setAttr ".t" -type "double3" 1.6599538810169179e-07 2.3311042962603779e-07 -9.3034843828831981e-08 ;
	setAttr ".r" -type "double3" -20.74648454230655 1.2724537323337357 6.9431141533131937 ;
	setAttr ".s" -type "double3" 0.99999999999999989 0.99999999999999978 0.99999999999999967 ;
	setAttr ".pv" -type "double3" 0.093943066439721695 -0.71634905733143406 -0.15396519984810175 ;
	setAttr ".roc" yes;
createNode ikHandle -n "L_Toe_ik" -p "L_Rev_Toe";
	setAttr ".t" -type "double3" -0.17003419358225713 0.31541277190715 -0.089240003859476502 ;
	setAttr ".pv" -type "double3" -0.69809292559611968 -0.10287171094949596 0.21856402438409828 ;
	setAttr ".roc" yes;
createNode transform -n "L_FootRotateCtrlGrp" -p "L_Rev_CBank";
	setAttr ".t" -type "double3" 13.994644999543301 0 -15.228092011955955 ;
createNode transform -n "l_foot_rotate_ctrl" -p "L_FootRotateCtrlGrp";
	addAttr -ci true -sn "Weight" -ln "Weight" -min 0 -max 1 -at "double";
	setAttr ".t" -type "double3" 0 6.9380950232850367 11.914680851308262 ;
	setAttr -k on ".Weight" 1;
createNode nurbsCurve -n "l_foot_rotate_ctrlShape" -p "l_foot_rotate_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 8 2 no 3
		13 -2 -1 0 1 2 3 4 5 6 7 8 9 10
		11
		0.78361162489122504 0 -0.78361162489122371
		-1.2643170607829324e-16 0 -1.1081941875543877
		-0.78361162489122427 0 -0.78361162489122416
		-1.1081941875543879 0 0
		-0.78361162489122449 0 0.78361162489122371
		-3.3392053635905195e-16 0 1.1081941875543881
		0.78361162489122382 0 0.7836116248912246
		1.1081941875543879 0 8.8817841970012523e-16
		0.78361162489122504 0 -0.78361162489122371
		-1.2643170607829324e-16 0 -1.1081941875543877
		-0.78361162489122427 0 -0.78361162489122416
		;
createNode nurbsCurve -n "l_foot_rotate_ctrlShape1" -p "l_foot_rotate_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 8 2 no 3
		13 -2 -1 0 1 2 3 4 5 6 7 8 9 10
		11
		0.78361162489122504 0.78361162489122194 0
		-1.2643170607829324e-16 1.1081941875543748 0
		-0.78361162489122427 0.78361162489122194 0
		-1.1081941875543879 0 0
		-0.78361162489122449 -0.78361162489122194 0
		-3.3392053635905195e-16 -1.1081941875543748 0
		0.78361162489122382 -0.78361162489122194 0
		1.1081941875543879 0 0
		0.78361162489122504 0.78361162489122194 0
		-1.2643170607829324e-16 1.1081941875543748 0
		-0.78361162489122427 0.78361162489122194 0
		;
createNode nurbsCurve -n "l_foot_rotate_ctrlShape2" -p "l_foot_rotate_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 8 2 no 3
		13 -2 -1 0 1 2 3 4 5 6 7 8 9 10
		11
		1.2601436025374959e-16 0.78361162489122194 -0.78361162489122371
		-6.7857323231109159e-17 0 -1.1081941875543877
		-2.219791070735184e-16 -0.78361162489122194 -0.78361162489122416
		-2.4606854055572997e-16 -1.1081941875543748 0
		-1.2601436025374919e-16 -0.78361162489122194 0.78361162489122371
		6.7857323231108764e-17 0 1.1081941875543881
		2.219791070735184e-16 0.78361162489122194 0.7836116248912246
		2.4606854055573036e-16 1.1081941875543748 8.8817841970012523e-16
		1.2601436025374959e-16 0.78361162489122194 -0.78361162489122371
		-6.7857323231109159e-17 0 -1.1081941875543877
		-2.219791070735184e-16 -0.78361162489122194 -0.78361162489122416
		;
createNode transform -n "L_LegPV_ctrlGrp";
createNode transform -n "l_leg_ctrl" -p "L_LegPV_ctrlGrp";
	setAttr ".t" -type "double3" 22.817357027156785 53.590312061032421 12.595440579460513 ;
	setAttr ".r" -type "double3" 93.96607509791788 14.418421007091416 15.499858571412489 ;
	setAttr ".s" -type "double3" 2.0535364413948156 1 2.0535364413948156 ;
createNode nurbsCurve -n "l_leg_ctrlShape" -p "l_leg_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 2 0 no 3
		7 0 0 0 1 2 2 2
		5
		-0.38399386349022863 4.2573685351256776e-17 -0.69528104561900206
		-0.44931793443791412 4.0380835015313633e-17 -0.65946908191697962
		-0.56996546699308825 3.4900319246073857e-17 -0.56996546711056317
		-0.65946908181691422 2.7512788518703874e-17 -0.44931793457279839
		-0.69528104549888847 2.3512842804192566e-17 -0.38399386370932614
		;
createNode nurbsCurve -n "l_leg_ctrlShape1" -p "l_leg_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		1 5 0 no 3
		6 0 1 2 3 4 5
		6
		-1.1519815904477793 -0.2883954949867551 -0.38399386348259285
		-1.1519815904477793 -0.2883954949867551 -0.76798772696518569
		-1.9199693174129653 -0.2883954949867551 1.2807332749298577e-16
		-1.1519815904477793 -0.2883954949867551 0.76798772696518569
		-1.1519815904477793 -0.2883954949867551 0.38399386348259285
		-0.69528104554589998 0 0.38399386348259285
		;
createNode nurbsCurve -n "l_leg_ctrlShape2" -p "l_leg_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 2 0 no 3
		7 0 0 0 1 2 2 2
		5
		-0.69528104549888869 -2.3512842804192541e-17 0.38399386370932576
		-0.65946908181691444 -2.7512788518703853e-17 0.44931793457279806
		-0.56996546704312112 -3.4900319241944207e-17 0.5699654670431209
		-0.44931793457279851 -4.0380835009186402e-17 0.65946908181691422
		-0.38399386370932614 -4.2573685343901955e-17 0.69528104549888847
		;
createNode nurbsCurve -n "l_leg_ctrlShape3" -p "l_leg_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 2 0 no 3
		7 0 0 0 1 2 2 2
		5
		0.38399386370932587 -4.2573685343901949e-17 0.69528104549888847
		0.44931793457279817 -4.0380835009186402e-17 0.65946908181691433
		0.56996546704312068 -3.4900319241944226e-17 0.56996546704312101
		0.65946908181691399 -2.7512788518703884e-17 0.44931793457279862
		0.69528104549888825 -2.3512842804192578e-17 0.38399386370932637
		;
createNode nurbsCurve -n "l_leg_ctrlShape4" -p "l_leg_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		3 2 0 no 3
		7 0 0 0 1 2 2 2
		5
		0.69528104549888869 2.3512842804192541e-17 -0.3839938637093257
		0.65946908181691455 2.751278851870385e-17 -0.44931793457279795
		0.56996546704312134 3.4900319241944195e-17 -0.56996546704312057
		0.44931793457279867 4.0380835009186384e-17 -0.65946908181691399
		0.38399386370932637 4.2573685343901936e-17 -0.69528104549888825
		;
createNode nurbsCurve -n "l_leg_ctrlShape5" -p "l_leg_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		1 6 0 no 3
		7 0 1 2 3 4 5 6
		7
		-0.38399386348259307 0 0.69528104554589942
		-0.38399386348259307 -0.2883954949867551 1.1519815904477788
		-0.76798772696518613 -0.2883954949867551 1.1519815904477788
		0 -0.2883954949867551 1.9199693174129639
		0.76798772696518613 -0.2883954949867551 1.1519815904477788
		0.38399386348259307 -0.2883954949867551 1.1519815904477788
		0.38399386348259307 0 0.69528104631388721
		;
createNode nurbsCurve -n "l_leg_ctrlShape6" -p "l_leg_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		1 6 0 no 3
		7 0 1 2 3 4 5 6
		7
		0.69528104631388776 0 0.38399386348259285
		1.1519815904477793 -0.2883954949867551 0.38399386348259285
		1.1519815904477793 -0.2883954949867551 0.76798772696518569
		1.9199693174129653 -0.2883954949867551 1.2807332749298577e-16
		1.1519815904477793 -0.2883954949867551 -0.76798772696518569
		1.1519815904477793 -0.2883954949867551 -0.38399386348259285
		0.69528104631388776 0 -0.38399386348259285
		;
createNode nurbsCurve -n "l_leg_ctrlShape7" -p "l_leg_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		1 6 0 no 3
		7 0 1 2 3 4 5 6
		7
		0.38399386348259307 0 -0.69528104631388721
		0.38399386348259307 -0.2883954949867551 -1.1519815904477788
		0.76798772696518613 -0.2883954949867551 -1.1519815904477788
		0 -0.2883954949867551 -1.9199693174129639
		-0.76798772696518613 -0.2883954949867551 -1.1519815904477788
		-0.38399386348259307 -0.2883954949867551 -1.1519815904477788
		-0.38399386348259307 0 -0.69528104631388721
		;
createNode nurbsCurve -n "l_leg_ctrlShape8" -p "l_leg_ctrl";
	setAttr -k off ".v";
	setAttr ".cc" -type "nurbsCurve"
		1 1 0 no 3
		2 0 1
		2
		-0.69528104631388776 0 -0.38399386348259285
		-1.1519815904477793 -0.2883954949867551 -0.38399386348259285
		;
createNode unitConversion -n "unitConversion6";
	setAttr ".cf" 0.017453292519943295;
createNode condition -n "condition1";
	setAttr ".op" 3;
createNode unitConversion -n "unitConversion3";
	setAttr ".cf" 57.295779513082323;
createNode unitConversion -n "unitConversion7";
	setAttr ".cf" 0.017453292519943295;
createNode unitConversion -n "unitConversion4";
	setAttr ".cf" 57.295779513082323;
createNode unitConversion -n "unitConversion5";
	setAttr ".cf" 57.295779513082323;
createNode unitConversion -n "unitConversion9";
	setAttr ".cf" 57.295779513082323;
createNode unitConversion -n "unitConversion8";
	setAttr ".cf" 57.295779513082323;
createNode unitConversion -n "unitConversion10";
	setAttr ".cf" 57.295779513082323;
createNode blendColors -n "blendColors1";
createNode condition -n "condition2";
	setAttr ".op" 2;
	setAttr ".cf" -type "float3" 0 0 1 ;
createNode unitConversion -n "unitConversion12";
	setAttr ".cf" 0.017453292519943295;
createNode unitConversion -n "unitConversion11";
	setAttr ".cf" 0.017453292519943295;
createNode unitConversion -n "unitConversion13";
	setAttr ".cf" 0.017453292519943295;
connectAttr "root_pointConstraint1.ctx" "root.tx";
connectAttr "root_pointConstraint1.cty" "root.ty";
connectAttr "root_pointConstraint1.ctz" "root.tz";
connectAttr "root.s" "c_spine01.is";
connectAttr "c_spine01.s" "l_hip.is";
connectAttr "l_hip.s" "l_knee.is";
connectAttr "l_knee.s" "l_ankle.is";
connectAttr "l_ankle.s" "l_ball.is";
connectAttr "l_ball.s" "l_toe.is";
connectAttr "l_toe.tx" "effector8.tx";
connectAttr "l_toe.ty" "effector8.ty";
connectAttr "l_toe.tz" "effector8.tz";
connectAttr "l_toe.opm" "effector8.opm";
connectAttr "l_ball.tx" "effector7.tx";
connectAttr "l_ball.ty" "effector7.ty";
connectAttr "l_ball.tz" "effector7.tz";
connectAttr "l_ball.opm" "effector7.opm";
connectAttr "l_ankle.tx" "effector1.tx";
connectAttr "l_ankle.ty" "effector1.ty";
connectAttr "l_ankle.tz" "effector1.tz";
connectAttr "l_ankle.opm" "effector1.opm";
connectAttr "root.pim" "root_pointConstraint1.cpim";
connectAttr "root.rp" "root_pointConstraint1.crp";
connectAttr "root.rpt" "root_pointConstraint1.crt";
connectAttr "root_pointConstraint1.w0" "root_pointConstraint1.tg[0].tw";
connectAttr "unitConversion6.o" "L_Rev_CBank.rz";
connectAttr "L_Rev_CBank.s" "L_Rev_EBank.is";
connectAttr "unitConversion7.o" "L_Rev_EBank.rz";
connectAttr "L_Rev_EBank.s" "L_Rev_Pivot.is";
connectAttr "l_foot_rotate_ctrl.ry" "L_Rev_Pivot.ry";
connectAttr "L_Rev_Pivot.s" "L_Rev_Heel.is";
connectAttr "unitConversion11.o" "L_Rev_Heel.rx";
connectAttr "L_Rev_Heel.s" "L_Rev_Toe.is";
connectAttr "unitConversion12.o" "L_Rev_Toe.rx";
connectAttr "L_Rev_Toe.s" "L_Rev_Ball.is";
connectAttr "unitConversion13.o" "L_Rev_Ball.rx";
connectAttr "L_Rev_Ball.s" "L_Rev_Ankle.is";
connectAttr "l_hip.msg" "L_Ankle_PV.hsj";
connectAttr "effector1.hp" "L_Ankle_PV.hee";
connectAttr "L_Leg_PV_poleVectorConstraint1.ctx" "L_Ankle_PV.pvx";
connectAttr "L_Leg_PV_poleVectorConstraint1.cty" "L_Ankle_PV.pvy";
connectAttr "L_Leg_PV_poleVectorConstraint1.ctz" "L_Ankle_PV.pvz";
connectAttr "L_Ankle_PV.pim" "L_Leg_PV_poleVectorConstraint1.cpim";
connectAttr "l_hip.pm" "L_Leg_PV_poleVectorConstraint1.ps";
connectAttr "l_hip.t" "L_Leg_PV_poleVectorConstraint1.crp";
connectAttr "l_leg_ctrl.t" "L_Leg_PV_poleVectorConstraint1.tg[0].tt";
connectAttr "l_leg_ctrl.rp" "L_Leg_PV_poleVectorConstraint1.tg[0].trp";
connectAttr "l_leg_ctrl.rpt" "L_Leg_PV_poleVectorConstraint1.tg[0].trt";
connectAttr "l_leg_ctrl.pm" "L_Leg_PV_poleVectorConstraint1.tg[0].tpm";
connectAttr "L_Leg_PV_poleVectorConstraint1.w0" "L_Leg_PV_poleVectorConstraint1.tg[0].tw"
		;
connectAttr "root.r" "L_AnkleCtrlGrp_orientConstraint1.tg[0].tr";
connectAttr "root.ro" "L_AnkleCtrlGrp_orientConstraint1.tg[0].tro";
connectAttr "root.pm" "L_AnkleCtrlGrp_orientConstraint1.tg[0].tpm";
connectAttr "root.jo" "L_AnkleCtrlGrp_orientConstraint1.tg[0].tjo";
connectAttr "L_AnkleCtrlGrp_orientConstraint1.w0" "L_AnkleCtrlGrp_orientConstraint1.tg[0].tw"
		;
connectAttr "l_ankle.msg" "L_Ball_ik.hsj";
connectAttr "effector7.hp" "L_Ball_ik.hee";
connectAttr "l_ball.msg" "L_Toe_ik.hsj";
connectAttr "effector8.hp" "L_Toe_ik.hee";
connectAttr "condition1.ctr" "unitConversion6.i";
connectAttr "unitConversion3.o" "condition1.ft";
connectAttr "unitConversion4.o" "condition1.ctr";
connectAttr "unitConversion5.o" "condition1.cfg";
connectAttr "l_foot_rotate_ctrl.rz" "unitConversion3.i";
connectAttr "condition1.ocg" "unitConversion7.i";
connectAttr "l_foot_rotate_ctrl.rz" "unitConversion4.i";
connectAttr "l_foot_rotate_ctrl.ry" "unitConversion5.i";
connectAttr "l_foot_rotate_ctrl.rx" "unitConversion9.i";
connectAttr "l_foot_rotate_ctrl.rx" "unitConversion8.i";
connectAttr "l_foot_rotate_ctrl.rx" "unitConversion10.i";
connectAttr "condition2.cfr" "blendColors1.c1r";
connectAttr "condition2.cfr" "blendColors1.c2g";
connectAttr "l_foot_rotate_ctrl.Weight" "blendColors1.b";
connectAttr "unitConversion8.o" "condition2.ft";
connectAttr "unitConversion9.o" "condition2.ctr";
connectAttr "unitConversion10.o" "condition2.cfg";
connectAttr "blendColors1.opr" "unitConversion12.i";
connectAttr "condition2.cfg" "unitConversion11.i";
connectAttr "condition2.cfg" "unitConversion13.i";
connectAttr "condition1.msg" ":defaultRenderUtilityList1.u" -na;
connectAttr "blendColors1.msg" ":defaultRenderUtilityList1.u" -na;
connectAttr "condition2.msg" ":defaultRenderUtilityList1.u" -na;
// End of foot_rig_template.ma
